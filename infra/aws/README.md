# AWS infrastructure

Terraform-managed AWS slice. Provisions only the pieces needed for elastic GPU training; everything else lives on the homelab or on GitHub.

The training image is hosted on **GHCR** (GitHub Container Registry), not ECR — see [`.github/workflows/build-training-image.yml`](../../.github/workflows/build-training-image.yml). Spot instances pull from GHCR directly.

## What gets created

| Resource | Purpose |
|---|---|
| VPC + 2 public subnets | Network for training Spot instances |
| Security group | Egress-only; ingress via Tailscale |
| S3 `hml-datasets-*` | Source datasets, mirrored from MinIO |
| S3 `hml-artifacts-*` | Run checkpoints, trained adapters, MLflow artifact store for cloud runs |
| Launch template | Spot config for `g6.xlarge` (L4 24GB), userdata pulls from GHCR and runs training |
| IAM role + instance profile | Scoped: read datasets, read/write artifacts, SSM session manager, optional GHCR PAT from SSM |

## Cost shape

- S3 + Terraform state: ~$1–3/month idle
- A training run (~1 hr on g6.xlarge Spot): ~$0.50–0.80
- Egress: budget $0 if you're staying within AWS; ~$0.09/GB out to homelab for adapter downloads (typically <1 GB per run)
- GHCR: free for public packages; free up to 500 MB private storage on the GitHub free tier

## Bootstrap (one-time)

1. Create state bucket + lock table manually or with the bootstrap script:

   ```bash
   aws s3 mb s3://hml-tfstate --region us-east-1
   aws dynamodb create-table \
     --table-name hml-tfstate-lock \
     --attribute-definitions AttributeName=LockID,AttributeType=S \
     --key-schema AttributeName=LockID,KeyType=HASH \
     --billing-mode PAY_PER_REQUEST \
     --region us-east-1
   ```

2. Copy `terraform.tfvars.example` to `terraform.tfvars`, fill in `owner` and (if different) `ghcr_owner`.

3. `terraform init && terraform plan && terraform apply`.

## GHCR auth on Spot instances

Two paths:

- **Public package (default for this lab)** — no auth needed. The userdata script pulls anonymously. To make your package public after the first push: GitHub → your profile → Packages → `hml-training` → Package settings → Change visibility → Public.

- **Private package** — store a PAT in SSM at `/hml/ghcr-pat` (SecureString) with `read:packages` scope. The IAM role grants the instance permission to read that one parameter. Userdata logs in automatically when the parameter exists.

  ```bash
  aws ssm put-parameter \
    --name /hml/ghcr-pat \
    --type SecureString \
    --value "ghp_xxxxxxxxxxxx" \
    --region us-east-1
  ```

## Kicking off a training run

Airflow's `train_qlora` DAG handles this end-to-end. Manual invocation for debugging:

```bash
aws ec2 run-instances \
  --launch-template "LaunchTemplateId=$(terraform output -raw training_launch_template_id),Version=\$Latest" \
  --subnet-id "$(terraform output -json training_subnet_ids | jq -r '.[0]')" \
  --tag-specifications "ResourceType=instance,Tags=[
    {Key=ImageTag,Value=<git-sha>},
    {Key=RunId,Value=<mlflow-run-id>},
    {Key=ConfigKey,Value=runs/<id>/config.yaml}
  ]"
```

The instance pulls the image from GHCR, runs `train.py`, uploads artifacts to S3, terminates itself.

## What's intentionally not here

- No EKS / ECS — training is one-shot Spot, not long-lived service
- No SageMaker — would obscure what's happening; explicit Spot is the article's point
- No NAT gateway — public subnet + egress SG is fine for this workload, saves $32/month
- No ECR — GHCR is the natural home for the training image since the source code is on GitHub; one fewer registry to manage
- No KMS CMK — default S3 SSE-AES is enough for non-sensitive datasets; swap if you need
