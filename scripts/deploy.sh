#!/usr/bin/env bash
# deploy.sh — Start the full Milvus Control Plane stack
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "==> Pulling Docker images (this may take a few minutes on first run)..."
docker compose pull --quiet

echo "==> Starting infrastructure: etcd, MinIO, PostgreSQL..."
docker compose up -d etcd minio postgres

echo "==> Waiting for PostgreSQL to be healthy..."
until docker compose exec -T postgres pg_isready -U controlplane -d controlplane > /dev/null 2>&1; do
  echo "    PostgreSQL not ready yet, retrying in 3s..."
  sleep 3
done
echo "    PostgreSQL is ready."

echo "==> Starting Milvus standalone..."
docker compose up -d milvus

echo "==> Waiting for Milvus to be healthy (up to 120s)..."
RETRIES=24
for i in $(seq 1 $RETRIES); do
  if docker compose exec -T milvus curl -sf http://localhost:9091/healthz > /dev/null 2>&1; then
    echo "    Milvus is healthy!"
    break
  fi
  if [ "$i" -eq "$RETRIES" ]; then
    echo "    WARNING: Milvus health check timed out. Check logs: docker compose logs milvus"
  else
    echo "    Attempt $i/$RETRIES — waiting 5s..."
    sleep 5
  fi
done

echo "==> Starting backend and frontend..."
docker compose up -d backend frontend

echo ""
echo "======================================================"
echo " Stack is running!"
echo ""
echo "  Dashboard:      http://localhost:3000"
echo "  API:            http://localhost:8000"
echo "  API Docs:       http://localhost:8000/docs"
echo "  MinIO Console:  http://localhost:9001  (minioadmin / minioadmin)"
echo "  Milvus gRPC:    localhost:19530"
echo "======================================================"
