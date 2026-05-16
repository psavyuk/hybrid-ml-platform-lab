variable "region" {
  type    = string
  default = "us-east-1"
}

variable "owner" {
  type        = string
  description = "Tag value for cost attribution. Your name / handle."
}

variable "project_prefix" {
  type        = string
  description = "Prefix for all resource names (bucket, repo, role, etc.). Keep short."
  default     = "hml"
}

variable "training_instance_types" {
  type        = list(string)
  description = "Spot fleet candidates, cheapest-first. L4 = g6.xlarge ($0.40-0.60/hr Spot)."
  default     = ["g6.xlarge", "g6.2xlarge", "g5.xlarge"]
}

variable "training_max_spot_price" {
  type        = string
  description = "Max $/hr on Spot. Empty = on-demand price ceiling."
  default     = "0.80"
}

variable "training_volume_size_gb" {
  type    = number
  default = 200
}

variable "training_ami_id" {
  type        = string
  description = "AWS Deep Learning AMI (PyTorch) in your region. See https://aws.amazon.com/releasenotes/aws-deep-learning-ami/"
  default     = ""
}

variable "homelab_tailscale_cidr" {
  type        = string
  description = "Tailscale CGNAT range, used for SG ingress if you go that route. Default tailnet 4via6 range."
  default     = "100.64.0.0/10"
}

variable "ssh_pubkey" {
  type        = string
  description = "Public SSH key for breakglass access to Spot instances. Tailscale SSH preferred."
  default     = ""
}

variable "ghcr_owner" {
  type        = string
  description = "GitHub owner (user or org) hosting the training image on GHCR."
  default     = "psavyuk"
}

variable "ghcr_image_name" {
  type        = string
  description = "GHCR image name (without registry/owner prefix)."
  default     = "hml-training"
}
