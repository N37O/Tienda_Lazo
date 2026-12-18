from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from config.permissions import admin_o_empleado
from config.session_Dependencia import get_db
from models.categoria import Category
from models.producto import Product, ProductIn, ProductOut, ProductUpdate, StockIn

router = APIRouter(prefix="/products", tags=["Productos"])


@router.get("", response_model=list[ProductOut], summary="Listar/buscar productos")
def list_products(
    q: str | None = Query(default=None, min_length=1, max_length=100, description="Búsqueda por nombre"),
    category_id: int | None = Query(default=None, gt=0),
    in_stock: bool = False,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Product).where(Product.is_active)
    if q:
        stmt = stmt.where(Product.name.icontains(q.strip(), autoescape=True))
    if category_id:
        category = db.get(Category, category_id)
        if category and category.parent_id is None:
            subcategory_ids = select(Category.id).where(Category.parent_id == category_id)
            stmt = stmt.where(or_(
                Product.category_id == category_id,
                Product.category_id.in_(subcategory_ids),
            ))
        else:
            stmt = stmt.where(Product.category_id == category_id)
    if in_stock:
        stmt = stmt.where(Product.stock > 0)
    return db.scalars(stmt.order_by(Product.name).offset(skip).limit(limit)).all()


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product or not product.is_active:
        raise HTTPException(404, "Producto no encontrado")
    return product


@router.post("", response_model=ProductOut, status_code=201, dependencies=[Depends(admin_o_empleado)])
def create_product(data: ProductIn, db: Session = Depends(get_db)):
    if not db.get(Category, data.category_id):
        raise HTTPException(422, "La categoría indicada no existe")
    product = Product(**data.model_dump())
    db.add(product)
    db.commit()
    return product


@router.patch("/{product_id}", response_model=ProductOut, dependencies=[Depends(admin_o_empleado)])
def update_product(product_id: int, data: ProductUpdate, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Producto no encontrado")
    changes = data.model_dump(exclude_unset=True)
    if "category_id" in changes and not db.get(Category, changes["category_id"]):
        raise HTTPException(422, "La categoría indicada no existe")
    if not changes:
        raise HTTPException(422, "Debes indicar al menos un campo para actualizar")
    for k, v in changes.items():
        if v is None and k in ("name", "price", "category_id", "is_active", "stock"):
            raise HTTPException(422, f"El campo '{k}' no puede ser nulo")
        setattr(product, k, v)
    db.commit()
    return product


@router.put("/{product_id}/stock", response_model=ProductOut, dependencies=[Depends(admin_o_empleado)])
def set_stock(product_id: int, data: StockIn, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Producto no encontrado")
    product.stock = data.stock
    db.commit()
    return product


@router.delete("/{product_id}", status_code=204, dependencies=[Depends(admin_o_empleado)],
               summary="Desactiva el producto (conserva el historial de pedidos)")
def deactivate_product(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Producto no encontrado")
    product.is_active = False
    db.commit()
