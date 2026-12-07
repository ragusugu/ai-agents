targetScope = 'resourceGroup'
param location string = 'eastus'
param operatorId string
param operatorIp string
resource subnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' = {
  name: 'sugandesk-vnet/sugan-runtime'
  properties: {
    addressPrefix: '10.82.1.0/24'
    networkSecurityGroup: { id: resourceId('Microsoft.Network/networkSecurityGroups','sugandesk-nsg') }
    serviceEndpoints: [{ service: 'Microsoft.CognitiveServices' }, { service: 'Microsoft.KeyVault' }]
  }
}
resource bootstrap 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'sugan-desk-bootstrap'
  location: location
}
resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: 'sugan-desk-kv-d35d78a9'
  location: location
  properties: {
    tenantId: tenant().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 30
    enablePurgeProtection: true
    publicNetworkAccess: 'Enabled'
    networkAcls: { defaultAction: 'Deny', bypass: 'AzureServices', virtualNetworkRules: [{ id: subnet.id }], ipRules: [{ value: '${operatorIp}/32' }] }
  }
}
resource readSecrets 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(vault.id,bootstrap.id,'secrets-read')
  scope: vault
  properties: { principalId: bootstrap.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions','4633458b-17de-408a-b874-0445c86b69e6') }
}
resource administerSecrets 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(vault.id,operatorId,'secrets-write')
  scope: vault
  properties: { principalId: operatorId, principalType: 'User', roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions','b86a8fe4-44ce-4948-aee5-eccb2c155cd7') }
}
output vaultUri string = vault.properties.vaultUri
output bootstrapClientId string = bootstrap.properties.clientId
