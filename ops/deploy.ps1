param(
    [Parameter(Mandatory=$true)][string]$ParametersFile,
    [switch]$Execute
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$subscription='c13edc96-9b36-40ad-b0f3-6111336ca4bd'
$group='suganeshwaran-hack26'
$compiled=Join-Path $root '.local-review/azure/main.compiled.json'
az bicep build --file (Join-Path $root 'infra/main.bicep') --outfile $compiled
if($LASTEXITCODE -ne 0){throw 'Bicep compilation failed.'}
az deployment group validate --subscription $subscription --resource-group $group --template-file $compiled --parameters "@$ParametersFile" --only-show-errors
if($LASTEXITCODE -ne 0){throw 'Azure validation failed; no deployment performed.'}
az deployment group what-if --subscription $subscription --resource-group $group --template-file $compiled --parameters "@$ParametersFile" --only-show-errors
if($LASTEXITCODE -ne 0){throw 'Azure what-if failed; no deployment performed.'}
if(-not $Execute){Write-Output 'Validation/preview only. Azure execution requires a later explicit user authorization.';exit 0}
# Do not run -Execute until the user authorizes deployment after readiness review.
az deployment group create --subscription $subscription --resource-group $group --name 'sugan-desk-c15' --template-file $compiled --parameters "@$ParametersFile" --only-show-errors
if($LASTEXITCODE -ne 0){throw 'Infrastructure deployment failed. No destructive rollback was attempted.'}
Write-Output 'Infrastructure created only. Install the reviewed image/state/secrets bundle, apply verified migrations/memberships/MCP pins, run ops/start.sh and complete the authenticated smoke gate before declaring Desk deployed.'
