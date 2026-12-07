// PostgreSQL is reached only through the existing East US VNet's private endpoint.
targetScope = 'resourceGroup'
@secure()
param pgAdminPassword string
resource appVnet 'Microsoft.Network/virtualNetworks@2024-05-01' existing = {
  name: 'sugandesk-vnet'
}
resource endpointSubnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' existing = {
  parent: appVnet
  name: 'data-endpoints'
}
resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: 'sugan-desk-pg-sample-d35d78a9'
  location: 'westus2'
  tags: { application: 'sugan-desk', profile: 'sample-one-vnet', approvedMonthlyEstimate: 'USD114.12' }
  sku: { name: 'Standard_B1ms', tier: 'Burstable' }
  properties: {
    administratorLogin: 'sugan_admin'
    administratorLoginPassword: pgAdminPassword
    version: '17'
    createMode: 'Default'
    highAvailability: { mode: 'Disabled' }
    storage: { storageSizeGB: 32, autoGrow: 'Disabled' }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    authConfig: { activeDirectoryAuth: 'Disabled', passwordAuth: 'Enabled' }
    network: { publicNetworkAccess: 'Disabled' }
  }
}
resource vector 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: pg
  name: 'azure.extensions'
  properties: { value: 'vector', source: 'user-override' }
}
resource db 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2024-08-01' = {
  parent: pg
  name: 'sugan_desk'
  properties: { charset: 'UTF8', collation: 'en_US.utf8' }
}
resource dns 'Microsoft.Network/privateDnsZones@2024-06-01' = {
  name: 'privatelink.postgres.database.azure.com'
  location: 'global'
  tags: { application: 'sugan-desk', profile: 'sample-one-vnet' }
}
resource link 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = {
  parent: dns
  name: 'app'
  location: 'global'
  properties: { registrationEnabled: false, virtualNetwork: { id: appVnet.id } }
}
resource endpoint 'Microsoft.Network/privateEndpoints@2024-05-01' = {
  name: 'sugan-desk-postgres-vm-pe'
  location: 'eastus'
  tags: { application: 'sugan-desk', profile: 'sample-one-vnet' }
  properties: {
    subnet: { id: endpointSubnet.id }
    privateLinkServiceConnections: [{ name: 'postgres', properties: { privateLinkServiceId: pg.id, groupIds: ['postgresqlServer'] } }]
  }
}
resource dnsGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2024-05-01' = {
  parent: endpoint
  name: 'default'
  properties: { privateDnsZoneConfigs: [{ name: 'postgres', properties: { privateDnsZoneId: dns.id } }] }
}
output postgresHost string = pg.properties.fullyQualifiedDomainName
