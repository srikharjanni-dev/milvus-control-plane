-- Database schema for Milvus Control Plane
-- This file is auto-executed when the PostgreSQL container initialises for the first time.

CREATE TABLE IF NOT EXISTS clusters (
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

CREATE INDEX IF NOT EXISTS idx_clusters_name   ON clusters(name);
CREATE INDEX IF NOT EXISTS idx_clusters_status ON clusters(status);

-- Seed a default entry for the local standalone deployment.
INSERT INTO clusters (name, deployment_type, status, milvus_host, milvus_port)
VALUES ('local-standalone', 'standalone', 'unknown', 'milvus', 19530)
ON CONFLICT (name) DO NOTHING;
