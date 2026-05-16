# Launch template for Spot training jobs. Not an ASG — Airflow kicks off
# a one-shot Spot Instance Request per training run.

resource "aws_launch_template" "training" {
  name_prefix   = "${var.project_prefix}-training-"
  image_id      = var.training_ami_id != "" ? var.training_ami_id : data.aws_ami.dlami.id
  instance_type = var.training_instance_types[0]

  iam_instance_profile {
    arn = aws_iam_instance_profile.training.arn
  }

  vpc_security_group_ids = [aws_security_group.training.id]

  block_device_mappings {
    device_name = "/dev/sda1"
    ebs {
      volume_size           = var.training_volume_size_gb
      volume_type           = "gp3"
      iops                  = 3000
      throughput            = 250
      delete_on_termination = true
      encrypted             = true
    }
  }

  metadata_options {
    http_tokens   = "required"
    http_endpoint = "enabled"
  }

  instance_market_options {
    market_type = "spot"
    spot_options {
      max_price                      = var.training_max_spot_price
      spot_instance_type             = "one-time"
      instance_interruption_behavior = "terminate"
    }
  }

  user_data = base64encode(templatefile("${path.module}/userdata/train.sh.tftpl", {
    ghcr_owner       = var.ghcr_owner
    ghcr_image       = "ghcr.io/${var.ghcr_owner}/${var.ghcr_image_name}"
    region           = var.region
    artifacts_bucket = aws_s3_bucket.artifacts.bucket
    datasets_bucket  = aws_s3_bucket.datasets.bucket
  }))

  tag_specifications {
    resource_type = "instance"
    tags = {
      Name = "${var.project_prefix}-training"
      Role = "training-spot"
    }
  }

  key_name = var.ssh_pubkey != "" ? aws_key_pair.training[0].key_name : null
}

resource "aws_key_pair" "training" {
  count      = var.ssh_pubkey != "" ? 1 : 0
  key_name   = "${var.project_prefix}-training-key"
  public_key = var.ssh_pubkey
}

# Deep Learning AMI (Ubuntu 22.04, PyTorch GPU). Owner = 898082745236 (AWS).
data "aws_ami" "dlami" {
  most_recent = true
  owners      = ["898082745236"]

  filter {
    name   = "name"
    values = ["Deep Learning OSS Nvidia Driver AMI GPU PyTorch* (Ubuntu 22.04) *"]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }
}
