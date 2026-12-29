from datetime import date, datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_validator,
)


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


class SolicitudVerificacion(EsquemaEntrada):
    email: Annotated[
        StrictStr,
        Field(
            min_length=3,
            max_length=254,
            pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        ),
    ]

    @field_validator("email", mode="before")
    @classmethod
    def normalizar_email(cls, valor):
        if not isinstance(valor, str):
            raise ValueError("El correo no es válido.")
        return valor.strip().lower()


class ConfirmacionVerificacion(EsquemaEntrada):
    email: Annotated[
        StrictStr,
        Field(
            min_length=3,
            max_length=254,
            pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        ),
    ]
    codigo: Annotated[StrictStr, Field(pattern=r"^[0-9]{6}$")]

    @field_validator("email", mode="before")
    @classmethod
    def normalizar_email(cls, valor):
        if not isinstance(valor, str):
            raise ValueError("El correo no es válido.")
        return valor.strip().lower()


class ReservaPublica(EsquemaEntrada):
    token_reserva: Annotated[
        StrictStr,
        Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$"),
    ]
    nombre: Annotated[StrictStr, Field(min_length=1, max_length=120)]
    telefono: Annotated[StrictStr, Field(min_length=1, max_length=32)]
    tipo_sesion_id: Annotated[StrictInt, Field(gt=0, le=2_147_483_647)]
    profesional_id: Annotated[StrictInt, Field(gt=0, le=2_147_483_647)]
    inicio: datetime

    @field_validator("nombre", "telefono", mode="before")
    @classmethod
    def limpiar_texto(cls, valor):
        if not isinstance(valor, str):
            raise ValueError("El dato no es válido.")
        return valor.strip()

    @field_validator("inicio", mode="before")
    @classmethod
    def limitar_longitud_inicio(cls, valor):
        if not isinstance(valor, str) or len(valor) > 40:
            raise ValueError("La fecha y hora no son válidas.")
        return valor

    @field_validator("inicio")
    @classmethod
    def exigir_zona_horaria(cls, valor):
        if valor.tzinfo is None or valor.utcoffset() is None:
            raise ValueError("La fecha y hora deben incluir zona horaria.")
        return valor
