// Same approved PG budget; retry independently of already-created cache/network.
targetScope = 'resourceGroup'
@secure()
param pgAdminPassword string

resource dataVnet 'Microsoft.Network/virtualNetworks@2024-05-01' existing = {
  name: 'sugan-desk-sample-data-vnet'
}
resource pgDns 'Microsoft.Network/privateDnsZones@2024-06-01' existing = {
  name: 'sugan-sample.postgres.database.azure.com'
}
resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: 'sugan-desk-pg-sample-d35d78a9'
  location: 'eastus2'
  tags: { application: 'sugan-desk', profile: 'sample-managed', approvedMonthlyEstimate: 'USD114.70' }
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
    network: { delegatedSubnetResourceId: '${dataVnet.id}/subnets/postgres', privateDnsZoneArmResourceId: pgDns.id, publicNetworkAccess: 'Disabled' }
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
output postgresHost string = pg.properties.fullyQualifiedDomainName
