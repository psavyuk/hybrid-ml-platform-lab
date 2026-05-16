resource "proxmox_virtual_environment_file" "platform_user_data" {
  content_type = "snippets"
  datastore_id = "local"
  node_name    = var.node_name

  source_raw {
    file_name = "hml-platform-user-data.yaml"
    data = templatefile("${path.module}/../cloud-init/user-data.yaml.tpl", {
      tailscale_authkey = var.tailscale_authkey
      ssh_pubkey        = var.ssh_pubkey
    })
  }
}

resource "proxmox_virtual_environment_vm" "platform" {
  name      = "hml-platform"
  node_name = var.node_name
  vm_id     = var.platform_vm_id

  description = "Hybrid ML Platform — k3s control plane, MLflow, Airflow, MinIO, observability"
  tags        = ["hml", "k3s", "platform"]

  clone {
    vm_id = var.template_id
    full  = true
  }

  cpu {
    cores = var.platform_cores
    type  = "host"
  }

  memory {
    dedicated = var.platform_memory_mb
  }

  disk {
    datastore_id = var.storage_pool
    interface    = "scsi0"
    size         = var.platform_disk_gb
    file_format  = "raw"
  }

  network_device {
    bridge = "vmbr0"
    model  = "virtio"
  }

  agent {
    enabled = true
  }

  initialization {
    datastore_id      = var.storage_pool
    user_data_file_id = proxmox_virtual_environment_file.platform_user_data.id

    user_account {
      keys     = [var.ssh_pubkey]
      username = "ubuntu"
    }

    ip_config {
      ipv4 {
        address = "dhcp"
      }
    }
  }

  operating_system {
    type = "l26"
  }
}
