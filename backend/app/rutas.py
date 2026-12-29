from flask import Blueprint, current_app, jsonify, request
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import BadRequest

from .esquemas import (
    CodigoGestion,
    ConfirmacionVerificacion,
    ParametrosHuecos,
    ReservaPublica,
    SolicitudVerificacion,
)
from .extensiones import db, limitador
from .models import Profesional, TipoSesion
from .services.correo import ErrorEnvioCorreo
from .services.disponibilidad import obtener_huecos_libres
from .services.reservas import (
    CitaNoCancelable,
    CitaNoEncontrada,
    DatosPacienteInvalidos,
    ErrorReserva,
    HuecoNoDisponible,
    SeguimientoRequiereValoracion,
    cancelar_cita_por_codigo,
    consultar_cita_por_codigo,
)
from .services.verificaciones import (
    ServicioVerificacionNoDisponible,
    TokenReservaNoValido,
    VerificacionNoValida,
    confirmar_verificacion,
    reservar_con_token,
    solicitar_verificacion,
)


api = Blueprint("api", __name__, url_prefix="/api")
_MENSAJE_CODIGO_NO_ENCONTRADO = "No se encontró una cita con ese código."


class _EntradaInvalida(Exception):
    def __init__(self, errores: list[dict] | None = None):
        self.errores = errores


def _respuesta_error(estado: int, codigo: str, mensaje: str):
    return jsonify(error={"codigo": codigo, "mensaje": mensaje}), estado


def _validar_modelo(modelo, datos):
    try:
        return modelo.model_validate(datos)
    except ValidationError as error:
        raise _EntradaInvalida(
            error.errors(include_input=False, include_url=False)
        ) from None


def _validar_json(modelo):
    if not request.is_json:
        raise _EntradaInvalida()
    try:
        datos = request.get_json()
    except BadRequest:
        raise _EntradaInvalida() from None
    return _validar_modelo(modelo, datos)


def _respuesta_cita_no_encontrada():
    return _respuesta_error(
        404,
        "cita_no_encontrada",
        _MENSAJE_CODIGO_NO_ENCONTRADO,
    )


def _respuesta_verificacion_no_valida():
    return _respuesta_error(
        400,
        "verificacion_no_valida",
        "No se pudo verificar el correo.",
    )


def _respuesta_token_reserva_no_valido():
    return _respuesta_error(
        400,
        "token_reserva_no_valido",
        "No se pudo validar la reserva.",
    )


def _respuesta_servicio_correo_no_disponible():
    return _respuesta_error(
        503,
        "servicio_no_disponible",
        "No se pudo completar la petición.",
    )


def _respuesta_entrada_invalida(error: _EntradaInvalida, codigo_gestion=False):
    if codigo_gestion and error.errores is not None and not any(
        detalle["type"] == "extra_forbidden" for detalle in error.errores
    ):
        return _respuesta_cita_no_encontrada()
    return _respuesta_error(
        400,
        "peticion_invalida",
        "Los datos de la petición no son válidos.",
    )


def _serializar_cita(cita):
    return {
        "fecha": cita.fecha.isoformat(),
        "hora": cita.hora.isoformat(timespec="minutes"),
        "tipo": cita.tipo_sesion,
        "modalidad": cita.modalidad,
        "estado": cita.estado,
    }


@api.post("/verificaciones")
@limitador.limit(
    lambda: current_app.config["API_VERIFICACIONES_SOLICITAR_LIMIT"]
)
def solicitar_codigo_verificacion():
    if current_app.config["EMAIL_BACKEND"] == "desactivado":
        return _respuesta_servicio_correo_no_disponible()

    try:
        datos = _validar_json(SolicitudVerificacion)
    except _EntradaInvalida as error:
        return _respuesta_entrada_invalida(error)

    try:
        solicitar_verificacion(datos.email)
    except (ErrorEnvioCorreo, ServicioVerificacionNoDisponible):
        return _respuesta_servicio_correo_no_disponible()

    return (
        jsonify(
            mensaje=(
                "Si la dirección puede verificarse, recibirás un correo "
                "con el código."
            )
        ),
        202,
    )


@api.post("/verificaciones/confirmar")
@limitador.limit(
    lambda: current_app.config["API_VERIFICACIONES_CONFIRMAR_LIMIT"]
)
def confirmar_codigo_verificacion():
    if current_app.config["EMAIL_BACKEND"] == "desactivado":
        return _respuesta_servicio_correo_no_disponible()

    try:
        datos = _validar_json(ConfirmacionVerificacion)
    except _EntradaInvalida:
        return _respuesta_verificacion_no_valida()

    try:
        token_reserva = confirmar_verificacion(datos.email, datos.codigo)
    except ServicioVerificacionNoDisponible:
        return _respuesta_servicio_correo_no_disponible()
    except VerificacionNoValida:
        return _respuesta_verificacion_no_valida()

    return jsonify(token_reserva=token_reserva)


@api.post("/citas")
@limitador.limit(lambda: current_app.config["API_CITAS_PUBLICA_LIMIT"])
def reservar_cita_publica():
    if current_app.config["EMAIL_BACKEND"] == "desactivado":
        return _respuesta_servicio_correo_no_disponible()

    try:
        datos = _validar_json(ReservaPublica)
    except _EntradaInvalida as error:
        errores_token = error.errores is not None and any(
            detalle.get("loc", ())[0:1] == ("token_reserva",)
            for detalle in error.errores
        )
        if errores_token or (
            request.is_json and "email" in (request.get_json(silent=True) or {})
        ):
            return _respuesta_token_reserva_no_valido()
        return _respuesta_entrada_invalida(error)

    try:
        cita, codigo_gestion = reservar_con_token(
            token_reserva=datos.token_reserva,
            nombre=datos.nombre,
            telefono=datos.telefono,
            tipo_sesion_id=datos.tipo_sesion_id,
            profesional_id=datos.profesional_id,
            inicio=datos.inicio,
        )
    except TokenReservaNoValido:
        return _respuesta_token_reserva_no_valido()
    except ServicioVerificacionNoDisponible:
        return _respuesta_servicio_correo_no_disponible()
    except ErrorEnvioCorreo:
        return _respuesta_servicio_correo_no_disponible()
    except SeguimientoRequiereValoracion:
        return _respuesta_error(
            400,
            "seguimiento_requiere_valoracion",
            "Debes reservar una valoración inicial antes de un seguimiento.",
        )
    except (DatosPacienteInvalidos, HuecoNoDisponible):
        return _respuesta_error(
            400,
            "reserva_no_disponible",
            "No se pudo completar la reserva solicitada.",
        )
    except ErrorReserva:
        return _respuesta_error(
            500,
            "error_interno",
            "No se pudo completar la petición.",
        )

    respuesta = _serializar_cita(cita)
    respuesta["codigo_gestion"] = codigo_gestion
    return jsonify(respuesta), 201


@api.get("/profesionales")
def listar_profesionales_activos():
    profesionales = db.session.execute(
        select(Profesional.id, Profesional.nombre, Profesional.especialidad)
        .where(Profesional.activo.is_(True))
        .order_by(Profesional.id)
    ).all()
    return jsonify(
        profesionales=[
            {
                "id": profesional.id,
                "nombre": profesional.nombre,
                "especialidad": profesional.especialidad,
            }
            for profesional in profesionales
        ]
    )


@api.get("/tipos-sesion")
def listar_tipos_sesion_activos():
    tipos_sesion = db.session.execute(
        select(TipoSesion.id, TipoSesion.nombre, TipoSesion.duracion_minutos)
        .where(TipoSesion.activo.is_(True))
        .order_by(TipoSesion.id)
    ).all()
    return jsonify(
        tipos_sesion=[
            {
                "id": tipo.id,
                "nombre": tipo.nombre,
                "duracion_minutos": tipo.duracion_minutos,
            }
            for tipo in tipos_sesion
        ]
    )


@api.get("/huecos")
@limitador.limit(lambda: current_app.config["API_HUECOS_LIMIT"])
def listar_huecos_libres():
    try:
        parametros = _validar_modelo(
            ParametrosHuecos,
            request.args.to_dict(flat=True),
        )
    except _EntradaInvalida as error:
        return _respuesta_entrada_invalida(error)

    try:
        huecos = obtener_huecos_libres(
            parametros.fecha,
            parametros.profesional_id,
            parametros.tipo_sesion_id,
        )
    except ValueError:
        return _respuesta_error(
            400,
            "parametros_invalidos",
            "No se pudieron validar los parámetros de disponibilidad.",
        )

    return jsonify(
        huecos=[
            {"inicio": inicio.isoformat(), "fin": fin.isoformat()}
            for inicio, fin in huecos
        ]
    )


@api.post("/citas/consulta")
@limitador.shared_limit(
    lambda: current_app.config["API_CODIGO_GESTION_LIMIT"],
    "gestion_cita",
)
def consultar_cita():
    try:
        datos = _validar_json(CodigoGestion)
    except _EntradaInvalida as error:
        return _respuesta_entrada_invalida(error, codigo_gestion=True)

    try:
        cita = consultar_cita_por_codigo(datos.codigo_gestion)
    except CitaNoEncontrada:
        return _respuesta_cita_no_encontrada()

    return jsonify(_serializar_cita(cita))


@api.post("/citas/cancelacion")
@limitador.shared_limit(
    lambda: current_app.config["API_CODIGO_GESTION_LIMIT"],
    "gestion_cita",
)
def cancelar_cita():
    try:
        datos = _validar_json(CodigoGestion)
    except _EntradaInvalida as error:
        return _respuesta_entrada_invalida(error, codigo_gestion=True)

    try:
        cita = cancelar_cita_por_codigo(datos.codigo_gestion)
    except CitaNoEncontrada:
        return _respuesta_cita_no_encontrada()
    except CitaNoCancelable:
        return _respuesta_error(
            400,
            "cita_no_cancelable",
            "La cita no se puede cancelar.",
        )
    except ErrorReserva:
        return _respuesta_error(
            500,
            "error_interno",
            "No se pudo completar la petición.",
        )

    return jsonify(_serializar_cita(cita))


@api.get("/salud")
def comprobar_salud():
    try:
        db.session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        db.session.rollback()
        return _respuesta_error(
            503,
            "servicio_no_disponible",
            "No se pudo completar la petición.",
        )

    return jsonify(estado="ok", base_de_datos="conectada")
