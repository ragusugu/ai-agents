targetScope = 'resourceGroup'
resource disk 'Microsoft.Compute/disks@2024-03-02' = {
  name: 'sugandesk-data-small'
  location: 'eastus'
  sku: { name: 'StandardSSD_LRS' }
  properties: { creationData: { createOption: 'Empty' }, diskSizeGB: 32 }
}
output id string = disk.id
