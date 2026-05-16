variable "proxmox_endpoint" {
  type        = string
  description = "Proxmox VE API endpoint URL, e.g. https://ms-a2.tailnet.ts.net:8006"
}

variable "proxmox_api_token" {
  type        = string
  description = "Proxmox API token in the form `<user>@<realm>!<tokenid>=<uuid>`"
  sensitive   = true
}

variable "proxmox_ssh_user" {
  type        = string
  description = "SSH user on the Proxmox host (provider uses this for cloud-init file upload)."
  default     = "root"
}

variable "node_name" {
  type        = string
  description = "Proxmox node name (visible in the web UI sidebar)."
  default     = "ms-a2"
}

variable "template_id" {
  type        = number
  description = "VMID of the prepared Ubuntu 24.04 cloud-init template."
  default     = 9000
}

variable "platform_vm_id" {
  type    = number
  default = 101
}

variable "platform_cores" {
  type    = number
  default = 12
}

variable "platform_memory_mb" {
  type    = number
  default = 49152  # 48 GB
}

variable "platform_disk_gb" {
  type    = number
  default = 500
}

variable "storage_pool" {
  type        = string
  description = "Proxmox storage pool for VM disks (e.g. local-lvm, local-zfs)."
  default     = "local-lvm"
}

variable "tailscale_authkey" {
  type        = string
  description = "Tailscale auth key (reusable, ephemeral, advertises tag:platform)."
  sensitive   = true
}

variable "ssh_pubkey" {
  type        = string
  description = "Public SSH key authorized on the platform VM."
}
