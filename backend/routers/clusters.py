from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from database import get_db
from models import Cluster
from schemas import ClusterCreate, ClusterResponse, ClusterUpdate

router = APIRouter()


@router.get("/", response_model=List[ClusterResponse])
def list_clusters(db: Session = Depends(get_db)):
    return db.query(Cluster).order_by(Cluster.created_at.desc()).all()


@router.post("/", response_model=ClusterResponse, status_code=status.HTTP_201_CREATED)
def create_cluster(payload: ClusterCreate, db: Session = Depends(get_db)):
    # Return 409 instead of a cryptic DB unique-constraint error
    if db.query(Cluster).filter(Cluster.name == payload.name).first():
        raise HTTPException(status_code=409, detail=f"Cluster '{payload.name}' already exists.")
    db_cluster = Cluster(**payload.model_dump())
    db.add(db_cluster)
    db.commit()
    db.refresh(db_cluster)
    return db_cluster


@router.get("/{cluster_id}", response_model=ClusterResponse)
def get_cluster(cluster_id: int, db: Session = Depends(get_db)):
    cluster = db.query(Cluster).filter(Cluster.id == cluster_id).first()
    if not cluster:
        raise HTTPException(status_code=404, detail="Cluster not found.")
    return cluster


@router.put("/{cluster_id}", response_model=ClusterResponse)
def update_cluster(cluster_id: int, payload: ClusterUpdate, db: Session = Depends(get_db)):
    cluster = db.query(Cluster).filter(Cluster.id == cluster_id).first()
    if not cluster:
        raise HTTPException(status_code=404, detail="Cluster not found.")
    # exclude_unset means only the fields the caller sent are updated
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(cluster, field, value)
    db.commit()
    db.refresh(cluster)
    return cluster


@router.delete("/{cluster_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_cluster(cluster_id: int, db: Session = Depends(get_db)):
    cluster = db.query(Cluster).filter(Cluster.id == cluster_id).first()
    if not cluster:
        raise HTTPException(status_code=404, detail="Cluster not found.")
    db.delete(cluster)
    db.commit()
