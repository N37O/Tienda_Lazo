from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from config.permissions import solo_cliente
from config.session_Dependencia import get_db
from models.carrito import CartAddIn, CartItem, CartItemOut, CartOut, CartQtyIn
from models.producto import Product, ProductOut
from models.usuario import User

router = APIRouter(prefix="/cart", tags=["Carrito"])


def _cart_out(db: Session, user: User) -> CartOut:
    rows = db.scalars(select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.id)).all()
    items = [
        CartItemOut(product=ProductOut.model_validate(r.product), quantity=r.quantity,
                    subtotal=r.product.price * r.quantity)
        for r in rows
    ]
    return CartOut(items=items, total=sum((i.subtotal for i in items), Decimal("0")))


def _active_product(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if not product or not product.is_active:
        raise HTTPException(404, "Producto no encontrado")
    return product


def _check_stock(product: Product, qty: int) -> None:
    if qty > product.stock:
        raise HTTPException(409, f"Stock insuficiente de '{product.name}' (disponible: {product.stock})")


@router.get("", response_model=CartOut)
def get_cart(user: User = Depends(solo_cliente), db: Session = Depends(get_db)):
    return _cart_out(db, user)


@router.post("/items", response_model=CartOut, status_code=201, summary="Agregar producto (suma cantidad)")
def add_item(data: CartAddIn, user: User = Depends(solo_cliente), db: Session = Depends(get_db)):
    product = _active_product(db, data.product_id)
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.product_id == product.id))
    new_qty = (item.quantity if item else 0) + data.quantity
    if new_qty > 100:
        raise HTTPException(422, "Máximo 100 unidades por producto")
    _check_stock(product, new_qty)
    if item:
        item.quantity = new_qty
    else:
        db.add(CartItem(user_id=user.id, product_id=product.id, quantity=new_qty))
    db.commit()
    return _cart_out(db, user)


@router.put("/items/{product_id}", response_model=CartOut, summary="Fijar cantidad")
def set_quantity(product_id: int, data: CartQtyIn, user: User = Depends(solo_cliente), db: Session = Depends(get_db)):
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id, CartItem.product_id == product_id))
    if not item:
        raise HTTPException(404, "El producto no está en el carrito")
    _check_stock(_active_product(db, product_id), data.quantity)
    item.quantity = data.quantity
    db.commit()
    return _cart_out(db, user)


@router.delete("/items/{product_id}", response_model=CartOut)
def remove_item(product_id: int, user: User = Depends(solo_cliente), db: Session = Depends(get_db)):
    db.execute(delete(CartItem).where(CartItem.user_id == user.id, CartItem.product_id == product_id))
    db.commit()
    return _cart_out(db, user)


@router.delete("", status_code=204)
def clear_cart(user: User = Depends(solo_cliente), db: Session = Depends(get_db)):
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    db.commit()
