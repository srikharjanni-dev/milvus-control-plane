from pydantic import BaseModel
from datetime import datetime
from typing import Any, Dict, List, Optional


class ClusterCreate(BaseModel):
    name: str
    deployment_type: str = "standalone"
    milvus_version: Optional[str] = None
    milvus_host: str = "localhost"
    milvus_port: int = 19530
    extra_metadata: Optional[Dict[str, Any]] = None


class ClusterUpdate(BaseModel):
    deployment_type: Optional[str] = None
    status: Optional[str] = None
    milvus_version: Optional[str] = None
    milvus_host: Optional[str] = None
    milvus_port: Optional[int] = None
    extra_metadata: Optional[Dict[str, Any]] = None


class ClusterResponse(BaseModel):
    id: int
    name: str
    deployment_type: str
    status: str
    milvus_version: Optional[str] = None
    milvus_host: str
    milvus_port: int
    created_at: datetime
    last_health_check: Optional[datetime] = None
    extra_metadata: Optional[Dict[str, Any]] = None

    model_config = {"from_attributes": True}


class HealthStatus(BaseModel):
    status: str
    milvus_connected: bool
    milvus_version: Optional[str] = None
    error: Optional[str] = None
    checked_at: datetime
