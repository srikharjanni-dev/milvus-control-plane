# Milvus Control Plane

A lightweight control-plane service and infrastructure automation for deploying, monitoring, and interacting with a Milvus vector database instance.

---

## Architecture

```
┌──────────────────────────────────────────────────────┐
│                   Docker Network                     │
│                                                      │
│   ┌──────────┐   ┌──────────┐   ┌────────────────┐  │
│   │  etcd    │   │  MinIO   │   │   PostgreSQL   │  │
│   │ :2379    │   │ :9000    │   │    :5432       │  │
│   └────┬─────┘   └────┬─────┘   └───────┬────────┘  │
│        └──────┬────────┘                │            │
│               ▼                         │            │
│   ┌───────────────────────┐             │            │
│   │   Milvus Standalone   │             │            │
│   │   gRPC :19530         │             │            │
│   │   HTTP  :9091         │             │            │
│   └──────────┬────────────┘             │            │
│              │                          │            │
│              ▼                          ▼            │
│   ┌──────────────────────────────────────────────┐  │
│   │         FastAPI Backend  :8000               │  │
│   │  (CRUD metadata + live Milvus/Docker data)   │  │
│   └──────────────────────┬───────────────────────┘  │
│                           │                          │
│   ┌───────────────────────▼───────────────────────┐  │
│   │      Nginx → Vanilla JS Dashboard  :3000      │  │
│   └───────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────┘
```

### Technology Choices

| Layer | Technology | Reason |
|-------|-----------|--------|
| Infrastructure | Docker Compose | Repeatable, single-command bring-up |
| Object store | MinIO (S3-compatible) | Required by Milvus; self-contained |
| Metadata DB | PostgreSQL 15 | Reliable relational store; JSONB for extras |
| Backend | FastAPI (Python) | Fast to develop; auto-generates OpenAPI docs |
| ORM | SQLAlchemy 2 | Robust, well-maintained |
| Milvus client | pymilvus 2.4 | Official Python SDK |
| Container inspection | docker-py | Read stats/logs from Docker socket |
| Frontend | Vanilla HTML/CSS/JS | Zero build step; straightforward to audit |
| Reverse proxy | Nginx | Serves static files; proxies `/api/` to backend |

---

## Prerequisites

- **Docker** ≥ 24.0 with **Docker Compose** ≥ 2.20
- **Python** 3.11+ (only for the standalone `milvus_ops.py` script)
- Linux / macOS / Windows with WSL2 (for the shell scripts) **or** Docker Desktop on Windows (scripts can be replaced by the equivalent `docker compose` commands below)

---

## Quick Start

### 1. Extract and enter the project

**From the zip archive:**
```bash
# The zip extracts to a folder called "control-plane"
cd control-plane
```

**Or clone from Git:**
```bash
git clone <repo-url>
cd control-plane
```

### 2. Start the full stack

**Linux / macOS / WSL2:**
```bash
chmod +x scripts/deploy.sh scripts/teardown.sh
./scripts/deploy.sh
```

**Windows (PowerShell / Command Prompt) — equivalent commands:**
```powershell
docker compose pull
docker compose up -d etcd minio postgres
# wait ~15 s for postgres, then:
docker compose up -d milvus
# wait ~60 s for milvus, then:
docker compose up -d backend frontend
```

Milvus can take up to 90 seconds to initialise on first start.

### 3. Open the dashboard

| Service | URL |
|---------|-----|
| Dashboard | <http://localhost:3000> |
| API | <http://localhost:8000> |
| Swagger UI | <http://localhost:8000/docs> |
| MinIO console | <http://localhost:9001> |

The **default cluster** (`local-standalone`) is automatically seeded into PostgreSQL. Click it in the sidebar and hit **Check Health** once Milvus is up.

### 4. Run the Milvus operations script

```bash
pip install pymilvus numpy          # one-time
python scripts/milvus_ops.py        # talks to localhost:19530
```

The script will:
1. Create collection `demo_vectors` (128-dim float vectors)
2. Insert 2 000 random embeddings in batches
3. Build an IVF\_FLAT index
4. Run a top-5 similarity search
5. Print ranked results and collection stats

### 5. Tear down

```bash
./scripts/teardown.sh          # prompts whether to delete volumes
# or:
docker compose down            # keep volumes
docker compose down -v         # also delete volumes
```

---

## REST API Reference

### Cluster CRUD

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/clusters/` | List all clusters |
| `POST` | `/api/clusters/` | Register a cluster |
| `GET` | `/api/clusters/{id}` | Get cluster metadata |
| `PUT` | `/api/clusters/{id}` | Update cluster fields |
| `DELETE` | `/api/clusters/{id}` | Remove cluster |

### Live Information (combines DB metadata + runtime data)

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/clusters/{id}/health` | Milvus connectivity and version |
| `GET` | `/api/clusters/{id}/collections` | Collection list and row counts |
| `GET` | `/api/clusters/{id}/components` | Container status and health |
| `GET` | `/api/clusters/{id}/metrics` | CPU and memory per container |
| `GET` | `/api/clusters/{id}/logs?tail=50` | Recent Docker logs |

Full interactive docs: <http://localhost:8000/docs>

---

## Database Schema

```sql
CREATE TABLE clusters (
    id                SERIAL PRIMARY KEY,
    name              VARCHAR(255) UNIQUE NOT NULL,
    deployment_type   VARCHAR(50)  NOT NULL DEFAULT 'standalone',
    status            VARCHAR(50)  NOT NULL DEFAULT 'unknown',
    milvus_version    VARCHAR(50),
    milvus_host       VARCHAR(255) NOT NULL DEFAULT 'localhost',
    milvus_port       INTEGER      NOT NULL DEFAULT 19530,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    last_health_check TIMESTAMPTZ,
    extra_metadata    JSONB
);
```

The schema is applied automatically by `migrations/init.sql` when the PostgreSQL container first starts, and also by SQLAlchemy's `create_all` on backend startup.

---

## Reliability Demonstration

The control plane is designed to degrade gracefully rather than crash when dependencies become unavailable.

### Simulate Milvus going down

```bash
docker compose stop milvus

# Health endpoint returns a structured error — does NOT return 500
curl http://localhost:8000/api/clusters/1/health
# → {"status":"unreachable","milvus_connected":false,"error":"...","checked_at":"..."}

# Metadata CRUD still works (PostgreSQL is unaffected)
curl http://localhost:8000/api/clusters/
# → full cluster list returned normally

# Bring Milvus back
docker compose start milvus
# Then call /health again — status reverts to "healthy"
```

**Detection:** The health endpoint probes Milvus's `/healthz` HTTP endpoint with a 4-second timeout. On failure, the cluster's `status` column is updated to `unreachable` and `last_health_check` is recorded. The dashboard dot turns red immediately.

### Simulate PostgreSQL going down

```bash
docker compose stop postgres

curl http://localhost:8000/api/clusters/
# → HTTP 500 (DB connection pool exhausted)

docker compose start postgres   # backend reconnects automatically (pool_pre_ping=True)
```

**Detection:** SQLAlchemy's `pool_pre_ping=True` validates connections before use; a failed query surfaces as a 500 with a clear DB error message in the response body and in container logs.

### Simulate MinIO going down

```bash
docker compose stop minio

# Milvus continues to serve queries from its local segment cache
# but new data flushes begin to fail
# Health check reflects Milvus process status, not MinIO
docker compose logs milvus     # shows MinIO connection errors
```

**Detection:** Component and log endpoints expose MinIO's container status directly. Persistent MinIO failure eventually causes Milvus to report unhealthy on `/healthz`.

---

## Assumptions and Known Limitations

1. **Single Docker host** — All containers run on the same machine. Distributed / Kubernetes deployments would replace the Docker-socket integration with the k8s API.
2. **Milvus image tag** — Uses `milvusdb/milvus:v2.4.21` (latest stable at time of writing). If a `v2.6.x` tag is available on [hub.docker.com/r/milvusdb/milvus](https://hub.docker.com/r/milvusdb/milvus/tags), update `docker-compose.yml` accordingly.
3. **Docker socket exposure** — Mounting `/var/run/docker.sock` into the backend grants broad host access. Acceptable for a local dev environment; in production, use the Docker HTTP API behind a proxy or switch to a metrics sidecar.
4. **No authentication** — The API has no auth layer. Add an OAuth2/API-key middleware (FastAPI's `SecurityScopes`) before any internet-facing deployment.
5. **On-demand health polling** — Health checks run when an endpoint is called. A production system would add a background scheduler (APScheduler / Celery Beat) for continuous polling.
6. **MinIO credentials** — Default `minioadmin/minioadmin` are fine locally. Rotate these in `docker-compose.yml` for shared environments.

---

## AI Tools Usage

GitHub Copilot (Claude Sonnet) was used to scaffold the initial project structure: FastAPI router boilerplate, SQLAlchemy model definitions, Docker Compose service configuration, and the dashboard layout. All generated code was reviewed end-to-end, adjusted for correctness against the running stack, and extended with project-specific logic. The reliability strategy (graceful degradation per dependency, health-check design, Docker-socket CPU delta calculation) was designed and validated manually.
