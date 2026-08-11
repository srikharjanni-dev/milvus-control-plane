"""
Live information endpoints — combine stored metadata with real-time data from
the running environment (Milvus HTTP API + Docker socket).

Design principle: every endpoint catches its own exceptions and returns a
structured error body instead of a 500, so the dashboard stays functional
even when Milvus or Docker is temporarily unavailable.
"""

import datetime
import logging
from typing import Any, Dict, List

import requests
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Cluster
from schemas import HealthStatus

try:
    from pymilvus import MilvusClient, connections, utility
    _PYMILVUS_OK = True
except Exception:
    _PYMILVUS_OK = False

try:
    import docker as docker_sdk
    _DOCKER_OK = True
except Exception:
    _DOCKER_OK = False

logger = logging.getLogger(__name__)
router = APIRouter()

# Containers that make up the Milvus standalone stack
_STACK_CONTAINERS = [
    "milvus-standalone",
    "milvus-etcd",
    "milvus-minio",
    "control-plane-postgres",
]


# ── helpers ──────────────────────────────────────────────────────────────────

def _get_cluster_or_404(cluster_id: int, db: Session) -> Cluster:
    cluster = db.query(Cluster).filter(Cluster.id == cluster_id).first()
    if not cluster:
        raise HTTPException(status_code=404, detail="Cluster not found.")
    return cluster


# Lightweight HTTP probe — faster than a gRPC connection for simple up/down checks
def _milvus_http_health(host: str, http_port: int = 9091) -> Dict[str, Any]:
    try:
        resp = requests.get(f"http://{host}:{http_port}/healthz", timeout=4)
        return {"reachable": True, "ok": resp.status_code == 200, "http_code": resp.status_code}
    except Exception as exc:
        return {"reachable": False, "ok": False, "error": str(exc)}


def _get_milvus_version(host: str, port: int) -> str | None:
    if not _PYMILVUS_OK:
        return None
    alias = f"probe_{host}_{port}"
    try:
        connections.connect(alias=alias, host=host, port=str(port), timeout=5)
        version = utility.get_server_version(using=alias)
        return version
    except Exception as exc:
        logger.debug("Version probe failed: %s", exc)
        return None
    finally:
        try:
            connections.disconnect(alias)
        except Exception:
            pass


def _docker_client():
    if not _DOCKER_OK:
        return None
    try:
        return docker_sdk.from_env()
    except Exception as exc:
        logger.warning("Docker socket unavailable: %s", exc)
        return None


# ── routes ────────────────────────────────────────────────────────────────────

@router.get("/{cluster_id}/health", response_model=HealthStatus)
def get_health(cluster_id: int, db: Session = Depends(get_db)):
    cluster = _get_cluster_or_404(cluster_id, db)
    checked_at = datetime.datetime.utcnow()

    probe = _milvus_http_health(cluster.milvus_host)
    version = _get_milvus_version(cluster.milvus_host, cluster.milvus_port) if probe["ok"] else None

    new_status = "running" if probe["ok"] else "unreachable"
    # Write status back to DB so the sidebar dot updates without the client calling /health explicitly
    cluster.status = new_status
    cluster.last_health_check = checked_at
    if version:
        cluster.milvus_version = version
    db.commit()

    return HealthStatus(
        status="healthy" if probe["ok"] else "unreachable",
        milvus_connected=probe["reachable"],
        milvus_version=version,
        error=probe.get("error"),
        checked_at=checked_at,
    )


@router.get("/{cluster_id}/collections")
def get_collections(cluster_id: int, db: Session = Depends(get_db)):
    cluster = _get_cluster_or_404(cluster_id, db)

    if not _PYMILVUS_OK:
        return {"error": "pymilvus is not installed in this environment.", "collections": []}

    try:
        client = MilvusClient(uri=f"http://{cluster.milvus_host}:{cluster.milvus_port}", timeout=5)
        names: List[str] = client.list_collections()
        collections = []
        for name in names:
            try:
                stats = client.get_collection_stats(name)
                load = client.get_load_state(name)
                collections.append({
                    "name": name,
                    "row_count": int(stats.get("row_count", 0)),
                    "load_state": str(load.get("state", "Unknown")),
                })
            except Exception as exc:
                collections.append({"name": name, "row_count": -1, "error": str(exc)})
        return {"collections": collections, "total": len(collections)}
    except Exception as exc:
        return {"error": str(exc), "collections": []}


@router.get("/{cluster_id}/metrics")
def get_metrics(cluster_id: int, db: Session = Depends(get_db)):
    cluster = _get_cluster_or_404(cluster_id, db)
    dc = _docker_client()
    if dc is None:
        return {"error": "Docker socket unavailable.", "containers": [], "cluster_name": cluster.name}

    containers_out = []
    for cname in _STACK_CONTAINERS:
        try:
            c = dc.containers.get(cname)
            s = c.stats(stream=False)

    # CPU% formula from Docker stats API: (cpu_delta / system_delta) * num_cpus * 100
            cpu_delta = (
                s["cpu_stats"]["cpu_usage"]["total_usage"]
                - s["precpu_stats"]["cpu_usage"]["total_usage"]
            )
            sys_delta = (
                s["cpu_stats"].get("system_cpu_usage", 0)
                - s["precpu_stats"].get("system_cpu_usage", 0)
            )
            ncpus = s["cpu_stats"].get("online_cpus", 1)
            cpu_pct = round((cpu_delta / sys_delta) * ncpus * 100.0, 2) if sys_delta > 0 else 0.0

            mem_usage = s["memory_stats"].get("usage", 0)
            mem_limit = s["memory_stats"].get("limit", 1)
            mem_pct = round((mem_usage / mem_limit) * 100.0, 2)

            containers_out.append({
                "name": cname,
                "cpu_percent": cpu_pct,
                "memory_usage_mb": round(mem_usage / 1_048_576, 2),
                "memory_limit_mb": round(mem_limit / 1_048_576, 2),
                "memory_percent": mem_pct,
            })
        except docker_sdk.errors.NotFound:
            containers_out.append({"name": cname, "error": "container not found"})
        except Exception as exc:
            containers_out.append({"name": cname, "error": str(exc)})

    return {"cluster_name": cluster.name, "containers": containers_out}


@router.get("/{cluster_id}/logs")
def get_logs(cluster_id: int, tail: int = 50, db: Session = Depends(get_db)):
    cluster = _get_cluster_or_404(cluster_id, db)
    dc = _docker_client()
    if dc is None:
        return {"error": "Docker socket unavailable.", "logs": []}

    logs = []
    for cname in _STACK_CONTAINERS:
        try:
            c = dc.containers.get(cname)
            raw = c.logs(tail=tail, timestamps=True).decode("utf-8", errors="replace")
            for line in raw.strip().splitlines():
                if line.strip():
                    logs.append({"container": cname, "log": line})
        except docker_sdk.errors.NotFound:
            logs.append({"container": cname, "log": "Container not found."})
        except Exception as exc:
            logs.append({"container": cname, "log": f"Error reading logs: {exc}"})

    return {"logs": logs[-200:], "total": len(logs)}


@router.get("/{cluster_id}/components")
def get_components(cluster_id: int, db: Session = Depends(get_db)):
    cluster = _get_cluster_or_404(cluster_id, db)
    dc = _docker_client()
    if dc is None:
        return {"error": "Docker socket unavailable.", "components": []}

    components = []
    for cname in _STACK_CONTAINERS:
        try:
            c = dc.containers.get(cname)
            state = c.attrs.get("State", {})
            health_obj = state.get("Health", {})
            components.append({
                "name": cname,
                "status": c.status,
                "health": health_obj.get("Status", "none") if health_obj else "none",
                "image": c.image.tags[0] if c.image.tags else "unknown",
                "started_at": state.get("StartedAt", ""),
            })
        except docker_sdk.errors.NotFound:
            components.append({"name": cname, "status": "not_found", "health": "none", "image": "unknown", "started_at": ""})
        except Exception as exc:
            components.append({"name": cname, "status": "error", "error": str(exc), "health": "none", "image": "unknown", "started_at": ""})

    return {"components": components}
