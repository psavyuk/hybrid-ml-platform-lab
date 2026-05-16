data "aws_iam_policy_document" "ec2_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "training" {
  name               = "${var.project_prefix}-training-instance-role"
  assume_role_policy = data.aws_iam_policy_document.ec2_assume.json
}

data "aws_iam_policy_document" "training_buckets" {
  statement {
    sid     = "DatasetRead"
    actions = ["s3:GetObject", "s3:ListBucket"]
    resources = [
      aws_s3_bucket.datasets.arn,
      "${aws_s3_bucket.datasets.arn}/*",
    ]
  }

  statement {
    sid = "ArtifactReadWrite"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
      "s3:DeleteObject",
      "s3:ListBucket",
      "s3:AbortMultipartUpload",
    ]
    resources = [
      aws_s3_bucket.artifacts.arn,
      "${aws_s3_bucket.artifacts.arn}/*",
    ]
  }

  # Optional: read the GHCR PAT from SSM Parameter Store for private packages.
  # Public packages don't require this; the userdata script skips login if the
  # parameter is missing.
  statement {
    sid       = "GhcrPatParam"
    actions   = ["ssm:GetParameter", "ssm:GetParameters"]
    resources = [
      "arn:aws:ssm:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:parameter/hml/ghcr-pat",
    ]
  }
}

resource "aws_iam_role_policy" "training_buckets" {
  name   = "training-buckets-and-ecr"
  role   = aws_iam_role.training.id
  policy = data.aws_iam_policy_document.training_buckets.json
}

resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.training.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "training" {
  name = "${var.project_prefix}-training-instance-profile"
  role = aws_iam_role.training.name
}
