import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from database import Base, engine
from routers import clusters, live

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Retry loop handles the race where the backend container starts before postgres is fully ready
    for attempt in range(10):
        try:
            Base.metadata.create_all(bind=engine)
            logger.info("Database tables ready")
            break
        except Exception as exc:
            logger.warning("DB not ready (attempt %d/10): %s", attempt + 1, exc)
            time.sleep(3)
    yield


app = FastAPI(
    title="Milvus Control Plane",
    description="Control plane API for deploying, monitoring, and interacting with Milvus.",
    version="1.0.0",
    lifespan=lifespan,
)

# Allow all origins so the Nginx-served frontend can reach the API without CORS errors
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(clusters.router, prefix="/api/clusters", tags=["clusters"])
app.include_router(live.router, prefix="/api/clusters", tags=["live"])


@app.get("/api/health", tags=["health"])
def api_health():
    return {"status": "ok", "service": "control-plane"}
