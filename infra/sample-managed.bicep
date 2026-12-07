targetScope = 'resourceGroup'

@secure()
param pgAdminPassword string

var location = 'eastus2'
var pgName = 'sugan-desk-pg-sample-d35d78a9'
var redisName = 'sugan-desk-redis-sample-d35d78a9'
var tags = { application: 'sugan-desk', profile: 'sample-managed', approvedMonthlyEstimate: 'USD114.70' }

resource existingVnet 'Microsoft.Network/virtualNetworks@2024-05-01' existing = {
  name: 'sugandesk-vnet'
}

resource dataNsg 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: 'sugan-desk-sample-data-nsg'
  location: location
  tags: tags
  properties: {
    securityRules: [
      {
        name: 'app-postgres'
        properties: {
          priority: 100
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourcePortRange: '*'
          destinationPortRange: '5432'
          sourceAddressPrefix: '10.82.1.0/24'
          destinationAddressPrefix: '10.84.1.0/24'
        }
      }
    ]
  }
}

resource dataVnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: 'sugan-desk-sample-data-vnet'
  location: location
  tags: tags
  properties: {
    addressSpace: { addressPrefixes: ['10.84.0.0/16'] }
    subnets: [
      {
        name: 'postgres'
        properties: {
          addressPrefix: '10.84.1.0/24'
          networkSecurityGroup: { id: dataNsg.id }
          delegations: [{ name: 'postgres', properties: { serviceName: 'Microsoft.DBforPostgreSQL/flexibleServers' } }]
        }
      }
      {
        name: 'endpoints'
        properties: { addressPrefix: '10.84.2.0/27', privateEndpointNetworkPolicies: 'Disabled' }
      }
    ]
  }
}

resource toData 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2024-05-01' = {
  parent: existingVnet
  name: 'sugan-desk-sample-data'
  properties: {
    remoteVirtualNetwork: { id: dataVnet.id }
    allowVirtualNetworkAccess: true
    allowForwardedTraffic: false
    allowGatewayTransit: false
    useRemoteGateways: false
  }
}
resource toApp 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2024-05-01' = {
  parent: dataVnet
  name: 'sugan-desk-app'
  properties: {
    remoteVirtualNetwork: { id: existingVnet.id }
    allowVirtualNetworkAccess: true
    allowForwardedTraffic: false
    allowGatewayTransit: false
    useRemoteGateways: false
  }
}

resource pgDns 'Microsoft.Network/privateDnsZones@2024-06-01' = {
  name: 'sugan-sample.postgres.database.azure.com'
  location: 'global'
  tags: tags
}
resource pgDataLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = {
  parent: pgDns
  name: 'data'
  location: 'global'
  properties: { registrationEnabled: false, virtualNetwork: { id: dataVnet.id } }
}
resource pgAppLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = {
  parent: pgDns
  name: 'app'
  location: 'global'
  properties: { registrationEnabled: false, virtualNetwork: { id: existingVnet.id } }
}
resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: pgName
  location: location
  tags: tags
  sku: { name: 'Standard_B1ms', tier: 'Burstable' }
  properties: {
    administratorLogin: 'sugan_admin'
    administratorLoginPassword: pgAdminPassword
    version: '17'
    availabilityZone: '2'
    createMode: 'Default'
    highAvailability: { mode: 'Disabled' }
    storage: { storageSizeGB: 32, autoGrow: 'Disabled' }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    authConfig: { activeDirectoryAuth: 'Disabled', passwordAuth: 'Enabled' }
    network: {
      delegatedSubnetResourceId: '${dataVnet.id}/subnets/postgres'
      privateDnsZoneArmResourceId: pgDns.id
      publicNetworkAccess: 'Disabled'
    }
  }
  dependsOn: [pgDataLink]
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

resource redis 'Microsoft.Cache/redisEnterprise@2025-07-01' = {
  name: redisName
  location: location
  tags: tags
  sku: { name: 'Balanced_B0' }
  properties: { highAvailability: 'Disabled', minimumTlsVersion: '1.2', publicNetworkAccess: 'Disabled' }
}
resource redisDb 'Microsoft.Cache/redisEnterprise/databases@2025-07-01' = {
  parent: redis
  name: 'default'
  properties: {
    clientProtocol: 'Encrypted'
    clusteringPolicy: 'NoCluster'
    evictionPolicy: 'AllKeysLRU'
    accessKeysAuthentication: 'Enabled'
    port: 10000
  }
}
resource redisDns 'Microsoft.Network/privateDnsZones@2024-06-01' = {
  name: 'privatelink.redis.azure.net'
  location: 'global'
  tags: tags
}
resource redisAppLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = {
  parent: redisDns
  name: 'app'
  location: 'global'
  properties: { registrationEnabled: false, virtualNetwork: { id: existingVnet.id } }
}
resource redisDataLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = {
  parent: redisDns
  name: 'data'
  location: 'global'
  properties: { registrationEnabled: false, virtualNetwork: { id: dataVnet.id } }
}
resource redisEndpoint 'Microsoft.Network/privateEndpoints@2024-05-01' = {
  name: 'sugan-desk-sample-redis-pe'
  location: location
  tags: tags
  properties: {
    subnet: { id: '${dataVnet.id}/subnets/endpoints' }
    privateLinkServiceConnections: [{ name: 'redis', properties: { privateLinkServiceId: redis.id, groupIds: ['redisEnterprise'] } }]
  }
}
resource redisDnsGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2024-05-01' = {
  parent: redisEndpoint
  name: 'default'
  properties: { privateDnsZoneConfigs: [{ name: 'redis', properties: { privateDnsZoneId: redisDns.id } }] }
}

output postgresHost string = pg.properties.fullyQualifiedDomainName
output redisHost string = redis.properties.hostName
output resourceGroupName string = resourceGroup().name
