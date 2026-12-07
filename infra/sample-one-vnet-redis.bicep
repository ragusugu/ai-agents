targetScope = 'resourceGroup'
resource appVnet 'Microsoft.Network/virtualNetworks@2024-05-01' existing = {
  name: 'sugandesk-vnet'
}
resource endpointSubnet 'Microsoft.Network/virtualNetworks/subnets@2024-05-01' = {
  parent: appVnet
  name: 'data-endpoints'
  properties: { addressPrefix: '10.82.2.0/27', privateEndpointNetworkPolicies: 'Disabled' }
}
resource cache 'Microsoft.Cache/redisEnterprise@2025-07-01' existing = {
  name: 'sugan-desk-redis-sample-d35d78a9'
}
resource dns 'Microsoft.Network/privateDnsZones@2024-06-01' existing = {
  name: 'privatelink.redis.azure.net'
}
resource endpoint 'Microsoft.Network/privateEndpoints@2024-05-01' = {
  name: 'sugan-desk-redis-vm-pe'
  location: 'eastus'
  tags: { application: 'sugan-desk', profile: 'sample-one-vnet' }
  properties: {
    subnet: { id: endpointSubnet.id }
    privateLinkServiceConnections: [{ name: 'redis', properties: { privateLinkServiceId: cache.id, groupIds: ['redisEnterprise'] } }]
  }
}
resource dnsGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2024-05-01' = {
  parent: endpoint
  name: 'default'
  properties: { privateDnsZoneConfigs: [{ name: 'redis', properties: { privateDnsZoneId: dns.id } }] }
}
output endpointId string = endpoint.id
