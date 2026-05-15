data "aws_availability_zones" "available" {
  state = "available"
}

resource "aws_vpc" "training" {
  cidr_block           = "10.42.0.0/16"
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = { Name = "${var.project_prefix}-training-vpc" }
}

resource "aws_internet_gateway" "training" {
  vpc_id = aws_vpc.training.id
  tags   = { Name = "${var.project_prefix}-igw" }
}

resource "aws_subnet" "training" {
  count                   = 2
  vpc_id                  = aws_vpc.training.id
  cidr_block              = cidrsubnet(aws_vpc.training.cidr_block, 8, count.index)
  availability_zone       = data.aws_availability_zones.available.names[count.index]
  map_public_ip_on_launch = true

  tags = { Name = "${var.project_prefix}-training-${data.aws_availability_zones.available.names[count.index]}" }
}

resource "aws_route_table" "training" {
  vpc_id = aws_vpc.training.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.training.id
  }

  tags = { Name = "${var.project_prefix}-training-rt" }
}

resource "aws_route_table_association" "training" {
  count          = length(aws_subnet.training)
  subnet_id      = aws_subnet.training[count.index].id
  route_table_id = aws_route_table.training.id
}

resource "aws_security_group" "training" {
  name        = "${var.project_prefix}-training-sg"
  description = "Training Spot instance. Egress all (model + dataset pulls). Ingress via Tailscale only."
  vpc_id      = aws_vpc.training.id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # No SSH ingress over public internet. Tailscale provides ingress.
  # Add a temporary breakglass rule manually if needed.
}
