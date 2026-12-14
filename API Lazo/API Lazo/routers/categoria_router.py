from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from config.permissions import solo_admin
from config.session_Dependencia import get_db
from models.categoria import Category, CategoryIn, CategoryOut
from models.producto import Product

router = APIRouter(prefix="/categories", tags=["Categorías"])


@router.get("", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.scalars(select(Category).order_by(Category.name)).all()


@router.post("", response_model=CategoryOut, status_code=201, dependencies=[Depends(solo_admin)])
def create_category(data: CategoryIn, db: Session = Depends(get_db)):
    if db.scalar(select(Category).where(Category.name.ilike(data.name))):
        raise HTTPException(409, "Ya existe una categoría con ese nombre")
    cat = Category(**data.model_dump())
    db.add(cat)
    db.commit()
    return cat


@router.put("/{category_id}", response_model=CategoryOut, dependencies=[Depends(solo_admin)])
def update_category(category_id: int, data: CategoryIn, db: Session = Depends(get_db)):
    cat = db.get(Category, category_id)
    if not cat:
        raise HTTPException(404, "Categoría no encontrada")
    dup = db.scalar(select(Category).where(Category.name.ilike(data.name), Category.id != category_id))
    if dup:
        raise HTTPException(409, "Ya existe una categoría con ese nombre")
    cat.name, cat.description = data.name, data.description
    db.commit()
    return cat


@router.delete("/{category_id}", status_code=204, dependencies=[Depends(solo_admin)])
def delete_category(category_id: int, db: Session = Depends(get_db)):
    cat = db.get(Category, category_id)
    if not cat:
        raise HTTPException(404, "Categoría no encontrada")
    if db.scalar(select(Product.id).where(Product.category_id == category_id).limit(1)):
        raise HTTPException(409, "No se puede eliminar: la categoría tiene productos")
    db.delete(cat)
    db.commit()
