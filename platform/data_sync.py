"""S3 ↔ MinIO sync using rclone semantics, implemented with boto3.

For large transfers prefer the standalone `rclone` CLI. This module is for
small-volume scripted operations (single-adapter promotion, eval result push)
where adding rclone to the runtime image is overkill.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import boto3
import click
from rich.console import Console
from rich.progress import Progress

console = Console()


@dataclass
class Endpoint:
    name: str
    endpoint_url: str | None  # None for AWS
    access_key: str
    secret_key: str
    region: str = "us-east-1"

    def client(self):
        return boto3.client(
            "s3",
            endpoint_url=self.endpoint_url,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region,
        )


def cloud_endpoint() -> Endpoint:
    return Endpoint(
        name="cloud",
        endpoint_url=None,
        access_key=os.environ["AWS_ACCESS_KEY_ID"],
        secret_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
    )


def homelab_endpoint() -> Endpoint:
    return Endpoint(
        name="home",
        endpoint_url=os.environ.get("MINIO_ENDPOINT", "http://ms-a2.tailnet.ts.net:9000"),
        access_key=os.environ.get("MINIO_ACCESS_KEY", "minio"),
        secret_key=os.environ["MINIO_SECRET_KEY"],
    )


def _list_objects(ep: Endpoint, bucket: str, prefix: str) -> Iterable[dict]:
    paginator = ep.client().get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            yield obj


def copy_prefix(src: Endpoint, src_bucket: str, src_prefix: str,
                dst: Endpoint, dst_bucket: str, dst_prefix: str) -> int:
    """Copy all objects under a prefix from src to dst. Returns count copied."""
    sc, dc = src.client(), dst.client()
    objects = list(_list_objects(src, src_bucket, src_prefix))

    if not objects:
        console.print(f"[yellow]No objects at {src.name}:{src_bucket}/{src_prefix}[/]")
        return 0

    count = 0
    with Progress() as bar:
        task = bar.add_task(f"[cyan]{src.name}→{dst.name}", total=len(objects))
        for obj in objects:
            key = obj["Key"]
            rel = key[len(src_prefix):].lstrip("/")
            dst_key = f"{dst_prefix.rstrip('/')}/{rel}" if rel else dst_prefix

            # Stream through memory. OK for <500MB adapters; switch to multipart for bigger.
            body = sc.get_object(Bucket=src_bucket, Key=key)["Body"].read()
            dc.put_object(Bucket=dst_bucket, Key=dst_key, Body=body)
            count += 1
            bar.advance(task)

    return count


@click.command()
@click.option("--direction", type=click.Choice(["cloud-to-home", "home-to-cloud"]), required=True)
@click.option("--src-bucket", required=True)
@click.option("--src-prefix", required=True)
@click.option("--dst-bucket", required=True)
@click.option("--dst-prefix", required=True)
def main(direction, src_bucket, src_prefix, dst_bucket, dst_prefix):
    if direction == "cloud-to-home":
        src, dst = cloud_endpoint(), homelab_endpoint()
    else:
        src, dst = homelab_endpoint(), cloud_endpoint()

    n = copy_prefix(src, src_bucket, src_prefix, dst, dst_bucket, dst_prefix)
    console.print(f"[green]Copied {n} objects[/]")


if __name__ == "__main__":
    main()
