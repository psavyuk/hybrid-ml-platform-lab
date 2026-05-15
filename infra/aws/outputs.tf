output "datasets_bucket" {
  value = aws_s3_bucket.datasets.bucket
}

output "artifacts_bucket" {
  value = aws_s3_bucket.artifacts.bucket
}

output "ecr_repository_url" {
  value = aws_ecr_repository.training.repository_url
}

output "training_launch_template_id" {
  value = aws_launch_template.training.id
}

output "training_subnet_ids" {
  value = aws_subnet.training[*].id
}

output "training_security_group_id" {
  value = aws_security_group.training.id
}

output "training_instance_profile_arn" {
  value = aws_iam_instance_profile.training.arn
}
