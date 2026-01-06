# API Hub Push Script

This tool automates the process of collecting API definitions from local YAML files (such as an arbitrary service definition or OpenAPI specs) and pushing them to [Google Cloud API Hub](https://cloud.google.com/apihub).

## Features

*   **Flexible Input**: Supports any YAML structure via configurable mappings.
*   **Dynamic Mapping**: Map specific fields from your YAML to API Hub metadata (ID, attributes, deployments, specs).
*   **CLI Overrides**: Override mapping configurations directly from the command line.
*   **Raw Spec Upload**: Automatically handles base64 encoding of input files for Spec contents.
*   **Dry Run**: Verify the generated payload before sending it to the API.

## Prerequisites

*   Python 3.x
*   Google Cloud SDK (`gcloud`) installed and authenticated.

## Installation

1.  Clone the repository.
2.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```
3.  Authenticate with Google Cloud:
    ```bash
    gcloud auth application-default login
    ```

## Usage

```bash
python3 push_to_api_hub.py \
  --project [PROJECT_ID] \
  --location [LOCATION] \
  --plugin-instance [PLUGIN_INSTANCE_ID] \
  --plugin-id [PLUGIN_ID] \
  --action-id [ACTION_ID] \
  --input-file [PATH_TO_YAML] \
  --mapping-config [PATH_TO_MAPPING_CONFIG] \
  --spec-type [SPEC_TYPE_ID] \
  --deployment-type [DEPLOYMENT_TYPE_ID] \
  [--mapping-override key=value ...] \
  [--dry-run]
```

### Arguments

*   `--project`: Google Cloud Project ID.
*   `--location`: API Hub Location (e.g., `us-central1`).
*   `--plugin-instance`: The ID of the Plugin Instance in API Hub.
*   `--plugin-id`: The ID of the Plugin (e.g., `custom-plugin`).
*   `--action-id`: The Action ID (e.g., `sync-metadata`).
*   `--input-file`: Path to the YAML file to ingest.
*   `--mapping-config`: Path to the YAML configuration file defining field mappings.
*   `--spec-type`: The Spec Type ID allowed in your API Hub (e.g., `openapi`).
*   `--deployment-type`: The Deployment Type ID allowed in your API Hub (e.g., `cloud-run`).
*   `--mapping-override`: (Optional) Override config values (e.g., `api.display_name=static:MyAPI`).
*   `--dry-run`: (Optional) Print the payload to stdout without making network requests.

## Configuration

The mapping configuration file (`mapping_config.yaml`) defines how to extract data from your input file.

### Structure

```yaml
api:
  root_list: "applications"     # JSONPath-like key to list of items. Empty string for root object.
  original_id: "key"            # Field path for API ID
  display_name: "name"          # Field path for Display Name
  description: "description"

version:
  id: "info.version"            # Field path for Version ID

deployment:
  root_list: "environments"     # Field path for deployments list (relative to api item)
  id: "name"
  display_name: "name"
  endpoint: "soaIntegration.endPoint" # Maps to connection details

spec:
  contract_url: "soaIntegration.contract" # Optional: URL to spec
  id: "static:my-spec"          # Optional: Override/Static ID for spec
  display_name: "info.title"    # Optional: Display name for spec
```

### Static Values

You can use `static:` prefix in `mapping_config.yaml` or `--mapping-override` to provide fixed values.
Example: `original_id: "static:my-fixed-id"`

## Examples

### 1. Pushing OpenAPI Spec (Single Root)

```bash
python3 push_to_api_hub.py \
  --project my-project \
  --location us-central1 \
  --plugin-instance my-instance \
  --plugin-id custom-plugin \
  --action-id sync-metadata \
  --input-file crm-api.yaml \
  --mapping-config crm_mapping_config.yaml \
  --spec-type openapi \
  --deployment-type apigee
```
