import requests
from requests.auth import HTTPBasicAuth
from datetime import datetime
import os
import time
import argparse

# Azure DevOps REST API configuration
organization = os.getenv('AZURE_DEVOPS_ORG')
project = os.getenv('AZURE_DEVOPS_PROJECT')
definition_id = os.getenv('AZURE_DEVOPS_DEFINITION_ID')
personal_access_token = os.getenv('AZURE_DEVOPS_PAT')
cleanup_before_date = os.getenv('AZURE_DEVOPS_CLEANUP_BEFORE_DATE')

if not personal_access_token:
    raise ValueError("AZURE_DEVOPS_PAT environment variable must be set")
if not organization:
    raise ValueError("AZURE_DEVOPS_ORG environment variable must be set")
if not project:
    raise ValueError("AZURE_DEVOPS_PROJECT environment variable must be set")
if not definition_id:
    raise ValueError("AZURE_DEVOPS_DEFINITION_ID environment variable must be set")
if not cleanup_before_date:
    raise ValueError("AZURE_DEVOPS_CLEANUP_BEFORE_DATE environment variable must be set (format: YYYY-MM-DD)")

try:
    definition_id = int(definition_id)
except ValueError:
    raise ValueError("AZURE_DEVOPS_DEFINITION_ID must be a valid integer")

try:
    cleanup_date = datetime.strptime(cleanup_before_date, '%Y-%m-%d')
except ValueError:
    raise ValueError("AZURE_DEVOPS_CLEANUP_BEFORE_DATE must be in YYYY-MM-DD format")

base_url = f'https://dev.azure.com/{organization}/{project}/_apis/build/builds'
headers = {'Content-Type': 'application/json'}

def get_builds(continuation_token=None):
    """Get builds with pagination support"""
    params = {
        'definitions': definition_id,
        'api-version': '7.1',
        '$top': 100
    }
    
    if continuation_token:
        params['continuationToken'] = continuation_token
    
    response = requests.get(base_url, headers=headers, params=params,
                            auth=HTTPBasicAuth('', personal_access_token))
    response.raise_for_status()
    
    data = response.json()
    builds = data.get('value', [])
    next_token = response.headers.get('x-ms-continuationtoken')
    
    return builds, next_token

def get_all_builds():
    """Get all builds using pagination"""
    all_builds = []
    continuation_token = None
    
    while True:
        builds, continuation_token = get_builds(continuation_token)
        all_builds.extend(builds)
        
        if not continuation_token:
            break
        
        print(f"Retrieved {len(all_builds)} builds so far...")
        time.sleep(0.1)  # Rate limiting
    
    return all_builds

def get_build_details(build_id):
    """Get detailed build information"""
    url = f'{base_url}/{build_id}?api-version=7.1'
    try:
        response = requests.get(url, headers=headers,
                               auth=HTTPBasicAuth('', personal_access_token))
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f'Failed to get details for build {build_id}: {e}')
        return None

def get_retention_leases(build_id):
    """Get retention leases for a build"""
    url = f'https://dev.azure.com/{organization}/{project}/_apis/build/retention/leases?api-version=7.1&definitionId={definition_id}&buildId={build_id}'
    try:
        response = requests.get(url, headers=headers,
                               auth=HTTPBasicAuth('', personal_access_token))
        response.raise_for_status()
        return response.json().get('value', [])
    except requests.exceptions.RequestException as e:
        print(f'Failed to get retention leases for build {build_id}: {e}')
        return []

def delete_retention_lease(lease_id, dry_run=False):
    """Delete a specific retention lease"""
    if dry_run:
        print(f'[DRY RUN] Would delete retention lease {lease_id}')
        return
        
    url = f'https://dev.azure.com/{organization}/{project}/_apis/build/retention/leases?ids={lease_id}&api-version=7.1'
    try:
        response = requests.delete(url, headers=headers,
                                   auth=HTTPBasicAuth('', personal_access_token))
        response.raise_for_status()
        print(f'Deleted retention lease {lease_id}')
    except requests.exceptions.RequestException as e:
        print(f'Failed to delete retention lease {lease_id}: {e}')
        raise

def update_build_retention(build_id, dry_run=False):
    """Remove keepForever flag with retry logic"""
    if dry_run:
        print(f'[DRY RUN] Would remove retention from build {build_id}')
        return
    
    url = f'{base_url}/{build_id}?api-version=7.1'
    patch_data = {"keepForever": False}
    
    for attempt in range(3):
        try:
            response = requests.patch(url, headers=headers, json=patch_data,
                                      auth=HTTPBasicAuth('', personal_access_token))
            response.raise_for_status()
            return
        except requests.exceptions.RequestException as e:
            if attempt == 2:
                print(f'Failed to update retention for build {build_id} after 3 attempts: {e}')
                raise
            time.sleep(2 ** attempt)

def delete_build(build_id, dry_run=False):
    """Delete build with retry logic"""
    if dry_run:
        print(f'[DRY RUN] Would delete build {build_id}')
        return
    
    url = f'{base_url}/{build_id}?api-version=7.1'
    
    for attempt in range(3):
        try:
            response = requests.delete(url, headers=headers,
                                       auth=HTTPBasicAuth('', personal_access_token))
            response.raise_for_status()
            return
        except requests.exceptions.RequestException as e:
            if response.status_code == 400:
                # Check the error details
                try:
                    error_details = response.json()
                    error_msg = error_details.get('message', 'Unknown error')
                    print(f'Cannot delete build {build_id}: {error_msg}')
                    return  # Don't retry 400 errors
                except:
                    print(f'Cannot delete build {build_id}: Bad Request (400)')
                    return
            elif response.status_code == 403:
                print(f'Access denied for build {build_id} - may have retention policy')
                return
            elif attempt == 2:
                print(f'Failed to delete build {build_id} after 3 attempts: {e}')
                raise
            time.sleep(2 ** attempt)

def main():
    parser = argparse.ArgumentParser(description='Clean old Azure DevOps builds')
    parser.add_argument('--dry-run', action='store_true', 
                        help='Show what would be done without making changes')
    args = parser.parse_args()
    
    print(f"Fetching all builds for definition {definition_id}...")
    builds = get_all_builds()
    print(f"Found {len(builds)} total builds")
    
    legacy_builds = []
    for build in builds:
        finish_time = build.get('finishTime')
        build_id = build['id']
        if finish_time:
            try:
                # Handle variable microsecond precision by parsing manually
                if finish_time.endswith('Z'):
                    finish_time = finish_time[:-1] + '+00:00'
                finish_date = datetime.fromisoformat(finish_time)
                if finish_date.date() < cleanup_date.date():
                    build_number = build.get('buildNumber', 'N/A')
                    legacy_builds.append((build_id, finish_date, build.get('keepForever', False), build_number))
            except ValueError as e:
                print(f'Could not parse date for build {build_id}: {finish_time} - {e}')
    
    print(f"Found {len(legacy_builds)} builds older than {cleanup_before_date}")
    
    if not legacy_builds:
        print("No legacy builds to process")
        return
    
    if args.dry_run:
        print("\n=== DRY RUN MODE ===")
    
    processed = 0
    for build_id, finish_date, keep_forever, build_number in legacy_builds:
        try:
            print(f'Processing build {build_id} ({build_number}) from {finish_date}')
            
            # Get build details to check for issues
            if not args.dry_run:
                build_details = get_build_details(build_id)
                if build_details:
                    status = build_details.get('status')
                    result = build_details.get('result')
                    if status in ['inProgress', 'notStarted']:
                        print(f'Skipping build {build_id} - status: {status}')
                        continue
            
            if keep_forever:
                print(f'Removing retention flag from build {build_id}')
                update_build_retention(build_id, args.dry_run)
            
            # Check for and remove retention leases
            leases = get_retention_leases(build_id)
            if leases:
                print(f'Found {len(leases)} retention lease(s) for build {build_id}')
                for lease in leases:
                    lease_id = lease.get('leaseId')
                    if lease_id:
                        print(f'Removing retention lease {lease_id}')
                        delete_retention_lease(lease_id, args.dry_run)
            
            print(f'Deleting build {build_id}')
            delete_build(build_id, args.dry_run)
            
            processed += 1
            if not args.dry_run and processed % 10 == 0:
                print(f"Processed {processed}/{len(legacy_builds)} builds, sleeping...")
                time.sleep(1)
                
        except Exception as e:
            print(f'Error processing build {build_id}: {e}')
            continue
    
    print(f"\nCompleted processing {processed}/{len(legacy_builds)} legacy builds")

if __name__ == '__main__':
    main()
