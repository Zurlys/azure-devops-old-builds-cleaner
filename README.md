# Azure DevOps Build Cleanup Tool

A Python script to automatically clean up old Azure DevOps builds to help manage storage and maintain build pipeline hygiene.

## Features

- Fetches all builds for a specific Azure DevOps build definition
- Identifies builds older than a configurable date threshold
- Removes retention policies and leases
- Deletes legacy builds with proper error handling
- Supports dry-run mode for safe testing
- Implements pagination and rate limiting
- Retry logic for resilient API operations

## Prerequisites

- Python 3.6+
- Azure DevOps Personal Access Token (PAT) with build permissions
- Access to the Azure DevOps organization and project

## Installation

1. Clone this repository
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Configuration

Set the following environment variables:

```bash
export AZURE_DEVOPS_ORG="your-organization"
export AZURE_DEVOPS_PROJECT="your-project"
export AZURE_DEVOPS_DEFINITION_ID="123"  # Build definition ID
export AZURE_DEVOPS_PAT="your-personal-access-token"
export AZURE_DEVOPS_CLEANUP_BEFORE_DATE="2025-01-01"  # Delete builds older than this date (YYYY-MM-DD)
```

## Usage

### Dry Run (Recommended First)
```bash
python main.py --dry-run
```

### Execute Cleanup
```bash
python main.py
```

## How It Works

1. **Fetch Builds**: Retrieves all builds for the specified definition using pagination
2. **Filter Legacy**: Identifies builds completed before the configured date threshold
3. **Remove Retention**: Clears `keepForever` flags and deletes retention leases
4. **Delete Builds**: Removes the build records from Azure DevOps
5. **Error Handling**: Skips builds that cannot be deleted (in progress, access denied, etc.)

## Safety Features

- **Dry Run Mode**: Preview what would be deleted without making changes
- **Status Checks**: Skips builds that are in progress or not started
- **Retry Logic**: Automatically retries failed operations
- **Rate Limiting**: Prevents API throttling
- **Graceful Error Handling**: Continues processing even if individual builds fail

## Permissions Required

Your Azure DevOps PAT needs the following scopes:
- **Build**: Read & Execute
- **Build**: Read & Write (for deletion)

## Warning

⚠️ **This tool permanently deletes build records.** Always run with `--dry-run` first to verify the builds to be deleted are correct.

## License

This project is licensed under the MIT License.