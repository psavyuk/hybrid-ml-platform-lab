output "platform_vm_id" {
  value = proxmox_virtual_environment_vm.platform.vm_id
}

output "platform_vm_name" {
  value = proxmox_virtual_environment_vm.platform.name
}

output "platform_node" {
  value = var.node_name
}
