#cloud-config
hostname: hml-platform
manage_etc_hosts: true
timezone: UTC

users:
  - name: ubuntu
    sudo: ALL=(ALL) NOPASSWD:ALL
    shell: /bin/bash
    ssh_authorized_keys:
      - ${ssh_pubkey}

package_update: true
package_upgrade: false
packages:
  - qemu-guest-agent
  - curl
  - ca-certificates
  - htop
  - jq
  - git
  - unattended-upgrades

write_files:
  - path: /etc/needrestart/conf.d/50-autorestart.conf
    content: |
      $nrconf{restart} = 'a';
    permissions: '0644'

runcmd:
  - systemctl enable --now qemu-guest-agent
  - curl -fsSL https://tailscale.com/install.sh | sh
  - tailscale up --authkey=${tailscale_authkey} --hostname=hml-platform --ssh --advertise-tags=tag:platform --accept-routes --accept-dns
  # Sanity: print tailnet IP into the cloud-init log
  - tailscale ip -4 || true

final_message: "hml-platform booted at $TIMESTAMP. Run infra/homelab/bootstrap.sh next."
