"""Tipos y clases base de Pydantic compartidos por los modelos."""
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

# Dinero: se valida como Decimal y se serializa como número JSON
Money = Annotated[Decimal, PlainSerializer(lambda v: float(v), return_type=float, when_used="json")]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
Phone = Annotated[str, Field(pattern=r"^\+?[0-9]{8,15}$")]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Strict(BaseModel):
    """Entrada: recorta espacios y rechaza campos desconocidos."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
