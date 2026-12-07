targetScope = 'resourceGroup'

@description('Existing approved East US resource group only; provision separately after authorization.')
@allowed(['eastus'])
param location string = 'eastus'
@minLength(3)
@maxLength(10)
param prefix string = 'sugandesk'
@description('Operator-reviewed unique lowercase public DNS label beginning with sugan.')
param dnsLabel string
@secure()
@description('Deployment-specific generated VM password; supplied through protected input, never a CLI argument.')
param adminPassword string
@description('Verified Canonical Ubuntu24.04 server image version; latest is intentionally not a default.')
param ubuntuImageVersion string
@minLength(1)
@maxLength(32)
param adminUsername string = 'sugandeskops'
@allowed(['Standard_D4as_v5'])
param vmSize string = 'Standard_D4as_v5'
@description('Created by sample-disk.bicep before applying this runtime template; never shrink the retired disk in place.')
param dataDiskName string = 'sugandesk-data-small'

var tags = { application: 'sugan-desk', challenge: '15', environment: 'review-ready' }
var inferenceUser = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'a97b65f3-24c7-4388-baec-2e87135dc908')

resource nsg 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: '${prefix}-nsg'
  location: location
  tags: tags
  properties: {
    securityRules: [
      { name: 'https', properties: { priority: 100, direction: 'Inbound', access: 'Allow', protocol: 'Tcp', sourcePortRange: '*', destinationPortRange: '443', sourceAddressPrefix: 'Internet', destinationAddressPrefix: '*' } }
      { name: 'acme-http', properties: { priority: 110, direction: 'Inbound', access: 'Allow', protocol: 'Tcp', sourcePortRange: '*', destinationPortRange: '80', sourceAddressPrefix: 'Internet', destinationAddressPrefix: '*' } }
      { name: 'deny-other-ingress', properties: { priority: 200, direction: 'Inbound', access: 'Deny', protocol: '*', sourcePortRange: '*', destinationPortRange: '*', sourceAddressPrefix: '*', destinationAddressPrefix: '*' } }
    ]
  }
}
resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: '${prefix}-vnet'
  location: location
  tags: tags
  properties: { addressSpace: { addressPrefixes: ['10.82.0.0/16'] } }
}
resource subnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' = {
  parent: vnet
  name: 'sugan-runtime'
  properties: {
    addressPrefix: '10.82.1.0/24'
    networkSecurityGroup: { id: nsg.id }
    serviceEndpoints: [{ service: 'Microsoft.CognitiveServices' }, { service: 'Microsoft.KeyVault' }]
  }
}
resource ip 'Microsoft.Network/publicIPAddresses@2024-05-01' = {
  name: '${prefix}-ip'
  location: location
  tags: tags
  sku: { name: 'Standard' }
  properties: { publicIPAllocationMethod: 'Static', dnsSettings: { domainNameLabel: dnsLabel } }
}
resource nic 'Microsoft.Network/networkInterfaces@2024-05-01' = {
  name: '${prefix}-nic'
  location: location
  tags: tags
  properties: {
    ipConfigurations: [{ name: 'primary', properties: { subnet: { id: subnet.id }, privateIPAllocationMethod: 'Dynamic', publicIPAddress: { id: ip.id } } }]
  }
}
resource bootstrapIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'sugan-desk-bootstrap'
  location: location
}
resource vm 'Microsoft.Compute/virtualMachines@2024-07-01' = {
  name: '${prefix}-vm'
  location: location
  tags: tags
  identity: { type: 'SystemAssigned, UserAssigned', userAssignedIdentities: { '${bootstrapIdentity.id}': {} } }
  properties: {
    hardwareProfile: { vmSize: vmSize }
    osProfile: {
      computerName: '${prefix}-vm'
      adminUsername: adminUsername
      adminPassword: adminPassword
      linuxConfiguration: {
        disablePasswordAuthentication: false
        provisionVMAgent: true
      }
    }
    storageProfile: {
      imageReference: { publisher: 'Canonical', offer: 'ubuntu-24_04-lts', sku: 'server', version: ubuntuImageVersion }
      osDisk: { createOption: 'FromImage', diskSizeGB: 64, managedDisk: { storageAccountType: 'Premium_LRS' }, deleteOption: 'Detach' }
      dataDisks: [{ lun: 1, name: dataDiskName, createOption: 'Attach', managedDisk: { id: resourceId('Microsoft.Compute/disks',dataDiskName) }, deleteOption: 'Detach' }]
    }
    networkProfile: { networkInterfaces: [{ id: nic.id }] }
    securityProfile: { securityType: 'TrustedLaunch', uefiSettings: { secureBootEnabled: true, vTpmEnabled: true } }
    diagnosticsProfile: { bootDiagnostics: { enabled: true } }
  }
}
resource foundry 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: 'sugan-desk-ai'
  location: location
  tags: tags
  kind: 'AIServices'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: 'sugan-desk-ai'
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
    networkAcls: { defaultAction: 'Deny', virtualNetworkRules: [{ id: subnet.id }] }
  }
}
resource kimi 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  parent: foundry
  name: 'sugan-kimi-k31'
  sku: { name: 'GlobalStandard', capacity: 50 }
  properties: {
    model: { format: 'MoonshotAI', name: 'Kimi-K3.1-Pro', version: '2026-11-04' }
    versionUpgradeOption: 'NoAutoUpgrade'
    raiPolicyName: 'Microsoft.Default'
  }
}
resource inferenceAccess 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(foundry.id, vm.id, inferenceUser)
  scope: foundry
  properties: { principalId: vm.identity.principalId, principalType: 'ServicePrincipal', roleDefinitionId: inferenceUser }
}
output deskOrigin string = 'https://${ip.properties.dnsSettings.fqdn}'
output vmName string = vm.name
output foundryEndpoint string = 'https://${foundry.name}.services.ai.azure.com/openai/v1'
output preparationOnly string = 'Infrastructure only. Runtime, identities, secret delivery, migrations, gate and smoke validation must pass before a service is ready.'
