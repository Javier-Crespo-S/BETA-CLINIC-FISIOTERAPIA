import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from ..extensiones import db
from ..models import Profesional, TipoSesion, VerificacionEmail
from .correo import (
    ErrorEnvioCorreo,
    enviar_codigo_verificacion,
    enviar_confirmacion_cita,
)
from .reservas import (
    CitaPublica,
    ErrorReserva,
    HuecoNoDisponible,
    cita_publica,
    crear_cita,
    obtener_o_crear_paciente,
)


_CADUCIDAD_CODIGO = timedelta(minutes=10)
_CADUCIDAD_TOKEN_RESERVA = timedelta(minutes=15)
_ESPERA_ENTRE_SOLICITUDES = timedelta(seconds=60)
_MAX_INTENTOS_CODIGO = 5


class ErrorVerificacion(Exception):
    """Error de dominio durante la verificación del correo."""


class VerificacionNoValida(ErrorVerificacion):
    """El código no existe, ha caducado o ya no se puede utilizar."""


class TokenReservaNoValido(ErrorVerificacion):
    """El token de reserva no existe, ha caducado o ya se consumió."""


class ServicioVerificacionNoDisponible(ErrorVerificacion):
    """La verificación por correo está desactivada."""


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _normalizar_email(email: str) -> str:
    return email.strip().lower()


def _hmac_codigo(email: str, codigo: str) -> str:
    clave = current_app.config["EMAIL_VERIFICATION_HMAC_KEY"].encode("utf-8")
    valor = f"{email}:{codigo}".encode("utf-8")
    return hmac.new(clave, valor, hashlib.sha256).hexdigest()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _generar_codigo() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _exigir_backend_activo() -> None:
    if current_app.config["EMAIL_BACKEND"] == "desactivado":
        raise ServicioVerificacionNoDisponible()


def solicitar_verificacion(email: str) -> None:
    _exigir_backend_activo()
    email_normalizado = _normalizar_email(email)
    ahora = _ahora_utc()

    db.session.execute(
        insert(VerificacionEmail)
        .values(email=email_normalizado)
        .on_conflict_do_nothing(index_elements=["email"])
    )
    verificacion = db.session.scalar(
        select(VerificacionEmail)
        .where(VerificacionEmail.email == email_normalizado)
        .with_for_update()
    )
    if verificacion is None:
        raise ErrorVerificacion("No se pudo iniciar la verificación.")

    if (
        verificacion.solicitado_en is not None
        and ahora - verificacion.solicitado_en < _ESPERA_ENTRE_SOLICITUDES
    ):
        db.session.commit()
        return

    codigo = _generar_codigo()
    verificacion.codigo_hmac = _hmac_codigo(email_normalizado, codigo)
    verificacion.codigo_expira_en = ahora + _CADUCIDAD_CODIGO
    verificacion.intentos_codigo = 0
    verificacion.solicitado_en = ahora
    verificacion.hash_token_reserva = None
    verificacion.token_expira_en = None
    verificacion.token_consumido_en = None
    db.session.commit()

    try:
        enviar_codigo_verificacion(email_normalizado, codigo)
    except ErrorEnvioCorreo:
        verificacion.codigo_hmac = None
        verificacion.codigo_expira_en = None
        db.session.commit()
        raise


def confirmar_verificacion(email: str, codigo: str) -> str:
    _exigir_backend_activo()
    email_normalizado = _normalizar_email(email)
    ahora = _ahora_utc()
    verificacion = db.session.scalar(
        select(VerificacionEmail)
        .where(VerificacionEmail.email == email_normalizado)
        .with_for_update()
    )
    if verificacion is None:
        raise VerificacionNoValida()

    if (
        verificacion.codigo_hmac is None
        or verificacion.codigo_expira_en is None
        or ahora >= verificacion.codigo_expira_en
        or verificacion.intentos_codigo >= _MAX_INTENTOS_CODIGO
    ):
        verificacion.codigo_hmac = None
        verificacion.codigo_expira_en = None
        db.session.commit()
        raise VerificacionNoValida()

    codigo_hmac = _hmac_codigo(email_normalizado, codigo)
    if not hmac.compare_digest(verificacion.codigo_hmac, codigo_hmac):
        verificacion.intentos_codigo += 1
        if verificacion.intentos_codigo >= _MAX_INTENTOS_CODIGO:
            verificacion.codigo_hmac = None
            verificacion.codigo_expira_en = None
        db.session.commit()
        raise VerificacionNoValida()

    token_reserva = secrets.token_urlsafe(32)
    verificacion.codigo_hmac = None
    verificacion.codigo_expira_en = None
    verificacion.hash_token_reserva = _hash_token(token_reserva)
    verificacion.token_expira_en = ahora + _CADUCIDAD_TOKEN_RESERVA
    verificacion.token_consumido_en = None
    db.session.commit()
    return token_reserva


def reservar_con_token(
    token_reserva: str,
    nombre: str,
    telefono: str,
    tipo_sesion_id: int,
    profesional_id: int,
    inicio: datetime,
) -> tuple[CitaPublica, str]:
    _exigir_backend_activo()
    ahora = _ahora_utc()
    verificacion = db.session.scalar(
        select(VerificacionEmail)
        .where(VerificacionEmail.hash_token_reserva == _hash_token(token_reserva))
        .with_for_update()
    )
    if (
        verificacion is None
        or verificacion.token_expira_en is None
        or ahora >= verificacion.token_expira_en
        or verificacion.token_consumido_en is not None
    ):
        raise TokenReservaNoValido()

    profesional = db.session.scalar(
        select(Profesional).where(
            Profesional.id == profesional_id,
            Profesional.activo.is_(True),
        )
    )
    tipo_sesion = db.session.scalar(
        select(TipoSesion).where(
            TipoSesion.id == tipo_sesion_id,
            TipoSesion.activo.is_(True),
        )
    )
    if profesional is None or tipo_sesion is None:
        raise HuecoNoDisponible("El hueco ya no está disponible.")

    try:
        paciente = obtener_o_crear_paciente(
            nombre,
            verificacion.email,
            telefono,
            confirmar=False,
        )
        paciente.email_verificado = True
        cita, codigo_gestion = crear_cita(
            paciente=paciente,
            profesional=profesional,
            tipo_sesion=tipo_sesion,
            inicio=inicio,
            confirmar=False,
        )
        verificacion.token_consumido_en = ahora
        frontend_url = current_app.config["FRONTEND_URL"].rstrip("/")
        enviar_confirmacion_cita(
            verificacion.email,
            f"{frontend_url}/cita#{codigo_gestion}",
        )
        db.session.commit()
    except (ErrorEnvioCorreo, ErrorReserva, SQLAlchemyError):
        db.session.rollback()
        raise

    return cita_publica(cita), codigo_gestion
