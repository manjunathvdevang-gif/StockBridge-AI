from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..database import get_db

router = APIRouter(tags=["Health"])


@router.get("/")
def root():
    return {
        "service": "StockBridge AI Backend",
        "status": "running",
        "docs": "/docs",
        "health": "/health",
        "orders": "/orders",
        "products": "/products",
    }


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "status": "healthy",
        "service": "StockBridge AI Backend",
    }


@router.get("/healthz")
def healthz(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "status": "healthy",
        "service": "StockBridge AI Backend",
    }
