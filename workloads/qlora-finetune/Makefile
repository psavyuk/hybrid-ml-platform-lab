# Convenience wrappers. The real orchestration is in Airflow DAGs.
.PHONY: image push train train-mac eval clean

IMAGE       ?= hml-training
TAG         ?= $(shell git rev-parse --short HEAD 2>/dev/null || echo dev)
ACCOUNT_ID  ?= $(shell aws sts get-caller-identity --query Account --output text)
REGION      ?= us-east-1
ECR         := $(ACCOUNT_ID).dkr.ecr.$(REGION).amazonaws.com
RUN_NAME    ?= run-$(shell date +%Y%m%dT%H%M%S)
CONFIG      ?= config/llama32-3b.yaml
CONFIG_MAC  ?= config/llama32-3b-mlx.yaml

image:
	docker build --platform linux/amd64 -t $(IMAGE):$(TAG) .

push: image
	aws ecr get-login-password --region $(REGION) | \
		docker login --username AWS --password-stdin $(ECR)
	docker tag  $(IMAGE):$(TAG) $(ECR)/$(IMAGE):$(TAG)
	docker push $(ECR)/$(IMAGE):$(TAG)
	@echo "Pushed $(ECR)/$(IMAGE):$(TAG)"

# Kick off a Spot training run. Tags the instance with the image tag + run id +
# the S3 location of the config. The userdata script picks them up.
train: push
	@cd ../../infra/aws && terraform output -raw artifacts_bucket > /tmp/.bucket
	@BUCKET=$$(cat /tmp/.bucket); \
	 RUN_ID=$(RUN_NAME); \
	 CONFIG_KEY=runs/$$RUN_ID/config.yaml; \
	 aws s3 cp $(CONFIG) s3://$$BUCKET/$$CONFIG_KEY; \
	 LT_ID=$$(cd ../../infra/aws && terraform output -raw training_launch_template_id); \
	 SUBNET=$$(cd ../../infra/aws && terraform output -json training_subnet_ids | jq -r '.[0]'); \
	 aws ec2 run-instances \
	   --launch-template "LaunchTemplateId=$$LT_ID,Version=\$$Latest" \
	   --subnet-id "$$SUBNET" \
	   --tag-specifications "ResourceType=instance,Tags=[\
	     {Key=Name,Value=hml-training-$$RUN_ID},\
	     {Key=ImageTag,Value=$(TAG)},\
	     {Key=RunId,Value=$$RUN_ID},\
	     {Key=ConfigKey,Value=$$CONFIG_KEY}]" \
	   --query 'Instances[0].InstanceId' --output text

train-mac:
	@echo "Running on Mac via MLX. Make sure mlx-lm is installed."
	python -m mlx_lm.lora --config $(CONFIG_MAC)

eval:
	python eval.py --config $(CONFIG)

clean:
	rm -rf /tmp/output __pycache__ */__pycache__
