from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from config.permissions import solo_admin
from config.session_Dependencia import get_db
from models.reporte import DeliveryReport, SalesReport
from services import reporte_service

router = APIRouter(prefix="/admin/reports", tags=["Reportes"], dependencies=[Depends(solo_admin)])


@router.get("/sales", response_model=SalesReport, summary="Ventas y estadísticas")
def sales(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db)):
    return reporte_service.sales_report(db, date_from, date_to)


@router.get("/deliveries", response_model=DeliveryReport, summary="Desempeño de entregas y tiempos")
def deliveries(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db)):
    return reporte_service.delivery_report(db, date_from, date_to)
