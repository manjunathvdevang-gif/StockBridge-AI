"""Deterministic inventory management: available = stock_on_hand - stock_reserved."""
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..models import Product


def available_stock(product: Product) -> int:
    return max(0, int(product.stock_on_hand) - int(product.stock_reserved))


def reserve_stock(db: Session, product_id: int, qty: int) -> Product:
    if qty < 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Quantity cannot be negative")
    if qty == 0:
        prod = db.query(Product).filter(Product.id == product_id).first()
        if not prod:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        return prod

    stmt = db.query(Product).filter(Product.id == product_id)
    if db.bind and db.bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()
    prod = stmt.first()
    if not prod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    avail = available_stock(prod)
    if qty > avail:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Insufficient available stock for {prod.sku_code}: requested {qty}, available {avail}",
        )

    prod.stock_reserved += qty
    db.flush()
    return prod
