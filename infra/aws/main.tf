terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }

  # Bootstrap note: create the state bucket + lock table by hand first
  # (or via `infra/aws/bootstrap/`), then enable this backend.
  backend "s3" {
    bucket         = "hml-tfstate"
    key            = "hybrid-ml-platform-lab/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "hml-tfstate-lock"
    encrypt        = true
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project   = "hybrid-ml-platform-lab"
      ManagedBy = "terraform"
      Owner     = var.owner
    }
  }
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
