import argparse
import yaml
import json
import datetime
import google.auth
from google.auth.transport.requests import Request
import urllib.request
import urllib.error
import sys

def parse_arguments():
    parser = argparse.ArgumentParser(description='Push API definitions to Google Cloud API Hub.')
    parser.add_argument('--project', required=True, help='Google Cloud Project ID')
    parser.add_argument('--location', required=True, help='API Hub Location')
    parser.add_argument('--plugin-instance', required=True, help='Plugin Instance ID')
    parser.add_argument('--plugin-id', required=True, help='Plugin ID (e.g., custom-plugin)')
    parser.add_argument('--action-id', required=True, help='Action ID')
    parser.add_argument('--input-file', required=True, help='Path to the input YAML file')
    parser.add_argument('--mapping-config', required=True, help='Path to the mapping configuration YAML file')
    parser.add_argument('--mapping-override', nargs='*', help='Override mapping config (e.g., api.display_name=static:MyAPI)')
    parser.add_argument('--spec-type', required=True, help='Spec Type ID (e.g., openapi)')
    parser.add_argument('--deployment-type', required=True, help='Deployment Type ID (e.g., cloud-run)')
    parser.add_argument('--dry-run', action='store_true', help='Print payload without sending request')
    return parser.parse_args()

def get_path(data, path_str, default=None):
    if not path_str:
        return default
    keys = path_str.split('.')
    val = data
    for key in keys:
        if isinstance(val, dict):
            val = val.get(key)
        else:
            return default
        if val is None:
            return default
    return val

def resolve_value(data, config_val, default=None):
    if not config_val:
        return default
    if isinstance(config_val, str) and config_val.startswith('static:'):
        return config_val[7:]
    return get_path(data, config_val, default)

def get_access_token():
    try:
        credentials, project = google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
        credentials.refresh(Request())
        return credentials.token, project
    except Exception as e:
        print(f"Warning: Could not get default credentials: {e}")
        return None, None

def map_yaml_to_api_hub(data, project, location, spec_type, deployment_type, raw_spec_content, config):
    api_metadata_list = []
    
    current_time = datetime.datetime.now(datetime.timezone.utc).isoformat()
    
    apps_list = data
    root_list_path = config.get('api', {}).get('root_list')
    
    if root_list_path:
        apps_list = data.get(root_list_path, [])
    
    # If apps_list is a dict (single item) or we want to treat root as item
    if isinstance(apps_list, dict):
        apps_list = [apps_list]
    elif not apps_list and not root_list_path:
         # Fallback: if data itself is the item and root_list was empty/missing
         apps_list = [data]

    if not apps_list:
        print(f"Warning: No APIs found using root list '{root_list_path}'")
        return []

    for app in apps_list:
        api_item = {}
        
        # Map API Basic Info
        api_item['originalId'] = resolve_value(app, config['api']['original_id'])
        api_item['originalUpdateTime'] = current_time
        api_item['api'] = {
            'displayName': resolve_value(app, config['api']['display_name']),
            'description': resolve_value(app, config['api']['description'], ''),
            'attributes': {}
        }

        # Map Owner
        owner_email = resolve_value(app, config.get('api', {}).get('owner_email'))
        owner_name = resolve_value(app, config.get('api', {}).get('owner_display_name'))
        if owner_email or owner_name:
            api_item['api']['owner'] = {}
            if owner_email:
                api_item['api']['owner']['email'] = owner_email
            if owner_name:
                api_item['api']['owner']['displayName'] = owner_name

        # Map Documentation
        doc_url = resolve_value(app, config.get('api', {}).get('documentation_url'))
        if doc_url:
            api_item['api']['documentation'] = {
                'externalUri': doc_url
            }

        # Map Standard API Attributes
        for attr_key in ['api_style', 'maturity_level', 'target_user', 'business_unit', 'team']:
            attr_val = resolve_value(app, config.get('api', {}).get(attr_key))
            if attr_val:
                json_key = ''.join(x.capitalize() or '_' for x in attr_key.split('_'))
                json_key = json_key[0].lower() + json_key[1:]
                api_item['api'][json_key] = {
                    'enumValues': {
                        'values': [{'id': attr_val}]
                    }
                }

        # Map Custom API Attributes
        custom_attrs = config.get('api', {}).get('attributes', {})
        for attr_name, attr_path in custom_attrs.items():
            attr_val = resolve_value(app, attr_path)
            if attr_val:
                full_attr_name = attr_name
                if not attr_name.startswith("projects/"):
                    full_attr_name = f"projects/{project}/locations/{location}/attributes/{attr_name}"
                api_item['api']['attributes'][full_attr_name] = {
                    'stringValues': {
                        'values': [str(attr_val)]
                    }
                }


        versions_map = {}
        
        # Try to get version ID from app scope first
        app_version_id = None
        if 'version' in config and 'id' in config['version']:
            app_version_id = resolve_value(app, config['version']['id'])
        if app_version_id:
            if app_version_id not in versions_map:
                 versions_map[app_version_id] = {
                    'originalId': app_version_id,
                    'originalUpdateTime': current_time,
                    'version': {
                        'displayName': app_version_id
                    },
                    'deployments': [],
                    'specs': []
                }

        deployments_list = []
        if 'deployment' in config and config['deployment'].get('root_list'):
             deployments_list = get_path(app, config['deployment']['root_list'], [])
        
        for env in deployments_list:
            version_id = '1.0.0'
            if 'version' in config and 'id' in config['version']:
                version_id = resolve_value(env, config['version']['id'], '1.0.0')
            
            if version_id not in versions_map:
                versions_map[version_id] = {
                    'originalId': version_id,
                    'originalUpdateTime': current_time,
                    'version': {
                        'displayName': version_id
                    },
                    'deployments': [],
                    'specs': []
                }
            
            deployment = {
                'originalId': resolve_value(env, config['deployment']['id']),
                'originalUpdateTime': current_time,
                'deployment': {
                    'displayName': resolve_value(env, config['deployment']['display_name']),
                    'endpoints': [],
                    'deploymentType': {
                        'enumValues': {
                            'values': [
                                {'id': deployment_type}
                            ]
                        }
                    }
                }
            }
            
            endpoint_url = resolve_value(env, config['deployment']['endpoint'])
            if endpoint_url:
                    deployment['deployment']['endpoints'] = [endpoint_url]
                    deployment['deployment']['resourceUri'] = endpoint_url
            
            versions_map[version_id]['deployments'].append(deployment)
            
            contract_url = resolve_value(env, config.get('spec', {}).get('contract_url'))
            if contract_url:
                 # Logic for deployment-specific spec (omitted for brevity if not needed for this task, but keeping for backward compat)
                 pass 

        # Add Spec from Input File to all versions (or just the app-level one?)
        # For now, let's add it to all versions found, or just the one we created.
        spec_config = config.get('spec', {})
        spec_id_template = spec_config.get('id')
        
        if spec_id_template and raw_spec_content:
             for ver_id, ver_data in versions_map.items():
                 # Check if spec already added?
                 # Create spec
                 spec_id = resolve_value(app, spec_config.get('id'), 'spec')
                 spec_display = resolve_value(app, spec_config.get('display_name'), 'Spec')
                 
                 spec = {
                    'originalId': spec_id,
                    'originalUpdateTime': current_time,
                    'spec': {
                        'displayName': spec_display,
                        'contents': {
                            'mimeType': 'application/yaml',
                            'contents': raw_spec_content
                        },
                        'specType': {
                            'enumValues': {
                                'values': [
                                    {'id': spec_type}
                                ]
                            }
                        }
                    }
                 }
                 ver_data['specs'].append(spec)

        api_item['versions'] = list(versions_map.values())
        api_metadata_list.append(api_item)

    return api_metadata_list

def send_to_api_hub(payload, token, project, location, dry_run=False):
    url = f"https://apihub.googleapis.com/v1/projects/{project}/locations/{location}:collectApiData"
    
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    json_data = json.dumps(payload, indent=2)
    
    if dry_run:
        print("--- DRY RUN: Request Payload ---")
        print(json_data)
        print("------------------------------")
        return

    req = urllib.request.Request(url, data=json_data.encode('utf-8'), headers=headers, method='POST')
    import ssl
    context = ssl._create_unverified_context()
    try:
        with urllib.request.urlopen(req, context=context) as response:
            print(f"Success! Response Code: {response.getcode()}")
            print(response.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        print(f"HTTP Error: {e.code} - {e.reason}")
        print(e.read().decode('utf-8'))
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"URL Error: {e.reason}")
        sys.exit(1)

def main():
    args = parse_arguments()
    
    try:
        with open(args.input_file, 'r') as f:
            yaml_data = yaml.safe_load(f)
    except Exception as e:
        print(f"Error reading YAML file: {e}")
        sys.exit(1)

    try:
        with open(args.input_file, 'rb') as f:
            raw_content = f.read()
            # API Hub expects base64 encoded string for bytes field in JSON
            import base64
            encoded_content = base64.b64encode(raw_content).decode('utf-8')
    except Exception as e:
        print(f"Error reading raw input file: {e}")
        sys.exit(1)

    try:
        with open(args.mapping_config, 'r') as f:
            mapping_config = yaml.safe_load(f)
    except Exception as e:
        print(f"Error reading mapping config file: {e}")
        sys.exit(1)

    if args.mapping_override:
        for override in args.mapping_override:
            if '=' in override:
                key, value = override.split('=', 1)
                keys = key.split('.')
                current_level = mapping_config
                for k in keys[:-1]:
                    if k not in current_level:
                        current_level[k] = {}
                    current_level = current_level[k]
                current_level[keys[-1]] = value
            else:
                 print(f"Warning: Invalid override format '{override}'. Expected key=value.")

    api_data = map_yaml_to_api_hub(yaml_data, args.project, args.location, args.spec_type, args.deployment_type, encoded_content, mapping_config)
    
    # Correcting plugin instance format if user passed just the ID or short name
    plugin_ref = args.plugin_instance
    if not plugin_ref.startswith("projects/"):
        plugin_ref = f"projects/{args.project}/locations/{args.location}/plugins/{args.plugin_id}/instances/{args.plugin_instance}"

    request_payload = {
        "actionId": args.action_id,
        "pluginInstance": plugin_ref,
        "collectionType": "COLLECTION_TYPE_UPSERT",
        "apiData": {
            "apiMetadataList": {
                "apiMetadata": api_data
            }
        }
    }

    if args.dry_run:
        send_to_api_hub(request_payload, "DUMMY_TOKEN", args.project, args.location, dry_run=True)
    else:
        token, default_project = get_access_token()
        if not token:
             print("Authentication failed. Make sure you have Application Default Credentials set up (gcloud auth application-default login).")
             # Fallback or exit? For now just try with empty token maybe? No, ApiHub requires auth.
             sys.exit(1)
        
        send_to_api_hub(request_payload, token, args.project, args.location)

if __name__ == "__main__":
    main()
