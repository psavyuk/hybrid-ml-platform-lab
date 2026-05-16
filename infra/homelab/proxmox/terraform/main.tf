terraform {
  required_version = ">= 1.6"

  required_providers {
    proxmox = {
      source  = "bpg/proxmox"
      version = "~> 0.66"
    }
  }
}

provider "proxmox" {
  endpoint  = var.proxmox_endpoint
  api_token = var.proxmox_api_token

  # Self-signed Proxmox cert by default. Replace once you wire ACME or a private CA.
  insecure = true

  ssh {
    agent    = true
    username = var.proxmox_ssh_user
  }
}
