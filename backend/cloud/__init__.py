"""Alibaba Cloud integrations (OSS object storage / failover sync)."""

from .oss_client import OSSClient, get_oss_client

__all__ = ["OSSClient", "get_oss_client"]
