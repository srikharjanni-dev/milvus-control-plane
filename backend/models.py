from sqlalchemy import Column, Integer, String, DateTime, JSON
from sqlalchemy.sql import func
from database import Base


class Cluster(Base):
    """Represents a registered Milvus deployment. Status and version are updated in-place by health checks."""

    __tablename__ = "clusters"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), unique=True, nullable=False, index=True)
    deployment_type = Column(String(50), nullable=False, default="standalone")  # standalone | distributed
    status = Column(String(50), nullable=False, default="unknown")  # unknown | running | unreachable | error
    milvus_version = Column(String(50), nullable=True)
    milvus_host = Column(String(255), nullable=False, default="localhost")
    milvus_port = Column(Integer, nullable=False, default=19530)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_health_check = Column(DateTime(timezone=True), nullable=True)
    # extra_metadata holds any free-form key-value data without requiring schema migrations
    extra_metadata = Column(JSON, nullable=True)
