from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator


class EsquemaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ParametrosHuecos(EsquemaEntrada):
    profesional_id: Annotated[int, Field(gt=0, le=2_147_483_647)]
    tipo_sesion_id: Annotated[int, Field(gt=0, le=2_147_483_647)]
    fecha: date

    @field_validator("profesional_id", "tipo_sesion_id", mode="before")
    @classmethod
    def limitar_longitud_id(cls, valor):
        if not isinstance(valor, str) or len(valor) > 10:
            raise ValueError("El identificador no es válido.")
        return valor

    @field_validator("fecha", mode="before")
    @classmethod
    def limitar_longitud_fecha(cls, valor):
        if not isinstance(valor, str) or len(valor) != 10:
            raise ValueError("La fecha no es válida.")
        return valor


class CodigoGestion(EsquemaEntrada):
    codigo_gestion: Annotated[
        StrictStr,
        Field(
            min_length=1,
            max_length=256,
            pattern=r"^[A-Za-z0-9_-]+$",
        ),
    ]
