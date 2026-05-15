"""Shared MLflow client helpers.

Both cloud training jobs and homelab serving code go through this module
so the registry stays the single source of truth.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

import mlflow
from mlflow.tracking import MlflowClient


DEFAULT_TRACKING_URI = "http://ms-a2.tailnet.ts.net:5000"


@dataclass
class RegisteredModel:
    name: str
    version: str
    stage: str
    source_uri: str
    run_id: str


def tracking_uri() -> str:
    return os.environ.get("MLFLOW_TRACKING_URI", DEFAULT_TRACKING_URI)


def client() -> MlflowClient:
    mlflow.set_tracking_uri(tracking_uri())
    return MlflowClient()


def get_alias(name: str, alias: str) -> RegisteredModel:
    """Resolve a registered model alias (e.g. 'production', 'candidate') to a concrete version.

    Prefer aliases over stages — stages are deprecated in MLflow 2.x.
    """
    c = client()
    mv = c.get_model_version_by_alias(name=name, alias=alias)
    return RegisteredModel(
        name=mv.name,
        version=mv.version,
        stage=alias,
        source_uri=mv.source,
        run_id=mv.run_id,
    )


def register_version(
    name: str,
    source_uri: str,
    run_id: Optional[str] = None,
    alias: Optional[str] = None,
    description: Optional[str] = None,
) -> RegisteredModel:
    """Register a model version from an artifact URI and optionally set an alias."""
    c = client()

    try:
        c.get_registered_model(name)
    except Exception:
        c.create_registered_model(name=name, description=description or f"Model {name}")

    mv = c.create_model_version(name=name, source=source_uri, run_id=run_id)

    if alias:
        c.set_registered_model_alias(name=name, alias=alias, version=mv.version)

    return RegisteredModel(
        name=mv.name,
        version=mv.version,
        stage=alias or "",
        source_uri=mv.source,
        run_id=mv.run_id or "",
    )
