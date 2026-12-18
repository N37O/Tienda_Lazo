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


def _validate_parent(db: Session, category_id: int | None, parent_id: int | None) -> None:
    if parent_id is None:
        return
    if parent_id == category_id:
        raise HTTPException(422, "Una categoría no puede ser subcategoría de sí misma")
    parent = db.get(Category, parent_id)
    if not parent:
        raise HTTPException(422, "La categoría padre indicada no existe")
    if parent.parent_id is not None:
        raise HTTPException(422, "Solo se permite un nivel de subcategorías")
    if category_id and db.scalar(
        select(Category.id).where(Category.parent_id == category_id).limit(1)
    ):
        raise HTTPException(409, "Una categoría con subcategorías debe permanecer como categoría principal")


@router.post("", response_model=CategoryOut, status_code=201, dependencies=[Depends(solo_admin)])
def create_category(data: CategoryIn, db: Session = Depends(get_db)):
    if db.scalar(select(Category).where(Category.name.ilike(data.name))):
        raise HTTPException(409, "Ya existe una categoría con ese nombre")
    _validate_parent(db, None, data.parent_id)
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
    _validate_parent(db, category_id, data.parent_id)
    cat.name, cat.description, cat.parent_id = data.name, data.description, data.parent_id
    db.commit()
    return cat


@router.delete("/{category_id}", status_code=204, dependencies=[Depends(solo_admin)])
def delete_category(category_id: int, db: Session = Depends(get_db)):
    cat = db.get(Category, category_id)
    if not cat:
        raise HTTPException(404, "Categoría no encontrada")
    if db.scalar(select(Product.id).where(Product.category_id == category_id).limit(1)):
        raise HTTPException(409, "No se puede eliminar: la categoría tiene productos")
    if db.scalar(select(Category.id).where(Category.parent_id == category_id).limit(1)):
        raise HTTPException(409, "No se puede eliminar: primero elimina sus subcategorías")
    db.delete(cat)
    db.commit()
