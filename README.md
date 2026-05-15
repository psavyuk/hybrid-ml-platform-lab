**Building a Hybrid ML Platform with AWS + Homelab**

Production-like hybrid ML infrastructure built around a local homelab and AWS burst compute.  This project explores practical approaches for running ML workloads across lightweight on-prem Kubernetes clusters and cloud infrastructure, focusing on cost-efficient experimentation, model training, orchestration, and inference workflows.

_K3s for lightweight Kubernetes orchestration across local and cloud environments_  
K3s is used as a lightweight Kubernetes distribution to orchestrate workloads across the local homelab and cloud infrastructure. The setup focuses on low operational overhead while still supporting container scheduling, GPU-enabled workloads, service discovery, scaling experiments, and reproducible deployment patterns similar to production Kubernetes environments.

_Airflow for pipeline scheduling and workflow automation_  
Airflow is used to orchestrate data pipelines, model training workflows, scheduled inference jobs, and infrastructure-related automation tasks across local and cloud environments.

_MLFlow for experiment tracking and model lifecycle management_  
MLFlow is integrated for experiment tracking, model versioning, artifact storage, and managing the lifecycle of trained models across different training runs and environments.

_Local GPU inference and training workloads_  
The platform supports local GPU-based inference and model training workloads to enable fast iteration cycles, low-latency experimentation, and reduced dependency on cloud compute for day-to-day development.

_AWS burst compute for scalable training and processing_  
AWS burst compute is used for scaling training and processing workloads beyond local hardware limits, allowing larger experiments and distributed processing without maintaining permanently overprovisioned infrastructure.

_Terraform for reproducible infrastructure provisioning_  
Terraform is used to provision and manage reproducible infrastructure configurations for cloud resources, networking, storage, and Kubernetes-related components.

_Monitoring and observability stack for system health and workload visibility_  
The monitoring and observability stack provides visibility into cluster health, workload execution, resource utilization, pipeline failures, and GPU consumption across the platform.

_Claude/Codex-assisted engineering workflows for infrastructure and platform automation_  
Claude Code and Codex-assisted workflows are explored for infrastructure generation, Kubernetes manifests, automation scaffolding, debugging workflows, and accelerating operational engineering tasks.
