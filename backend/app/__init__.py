import os
import uuid
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, jsonify, request
from sqlalchemy.exc import ArgumentError
from sqlalchemy.engine import make_url
from dotenv import load_dotenv
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from .extensiones import db, limitador, migraciones
from . import models
from .rutas import api


_METODOS_CORS = ("GET", "POST", "OPTIONS")
_CABECERAS_CORS = ("Content-Type",)
_EDAD_MAXIMA_PREFLIGHT = "600"


def _configuracion_de_pruebas() -> dict:
    url_pruebas = os.environ.get("TEST_DATABASE_URL")
    if not url_pruebas:
        raise RuntimeError("Define TEST_DATABASE_URL para ejecutar las pruebas.")

    try:
        url = make_url(url_pruebas)
        from .config import Config

        url_desarrollo = make_url(Config.SQLALCHEMY_DATABASE_URI)
    except (ArgumentError, ValueError) as error:
        raise RuntimeError(
            "TEST_DATABASE_URL o DATABASE_URL no es una URL válida."
        ) from error

    if url.get_backend_name() != "postgresql":
        raise RuntimeError("TEST_DATABASE_URL debe apuntar a PostgreSQL.")

    nombre_base = url.database or ""
    if not nombre_base.endswith("_test") or nombre_base == "beta_clinic_dev":
        raise RuntimeError(
            "El nombre de la base de pruebas debe terminar en «_test»."
        )
    if nombre_base == url_desarrollo.database:
        raise RuntimeError(
            "TEST_DATABASE_URL debe apuntar a una base distinta de DATABASE_URL."
        )

    return {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": url_pruebas,
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "CORS_ALLOWED_ORIGINS": "",
        "RATELIMIT_STORAGE_URI": "memory://",
        "API_DEFAULT_LIMIT": "120 per minute",
        "API_HUECOS_LIMIT": "60 per minute",
        "API_CODIGO_GESTION_LIMIT": "10 per minute",
        "API_VERIFICACIONES_SOLICITAR_LIMIT": "5 per minute",
        "API_VERIFICACIONES_CONFIRMAR_LIMIT": "10 per minute",
        "API_CITAS_PUBLICA_LIMIT": "10 per minute",
        "TRUSTED_PROXY_COUNT": "0",
        "EMAIL_BACKEND": "memoria",
        "EMAIL_VERIFICATION_HMAC_KEY": "clave-ficticia-de-prueba-sin-secreto-123456",
        "FRONTEND_URL": "https://tu-frontend.example",
        "DEBUG": False,
    }


def _origenes_cors(valor: str) -> frozenset[str]:
    origenes = set()
    for origen in valor.split(","):
        origen = origen.strip()
        if not origen:
            continue
        if origen.lower() == "null" or "*" in origen:
            raise RuntimeError("CORS_ALLOWED_ORIGINS no admite «*» ni «null».")

        try:
            partes = urlsplit(origen)
            partes.port
            dominio_valido = _dominio_cors_valido(partes.hostname or "")
        except ValueError as error:
            raise RuntimeError(
                "CORS_ALLOWED_ORIGINS contiene un origen no válido."
            ) from error

        if (
            partes.scheme not in {"http", "https"}
            or not dominio_valido
            or partes.netloc.endswith(":")
            or partes.username is not None
            or partes.password is not None
            or partes.path
            or partes.query
            or partes.fragment
            or "?" in origen
            or "#" in origen
            or any(caracter.isspace() for caracter in origen)
        ):
            raise RuntimeError(
                "CORS_ALLOWED_ORIGINS contiene un origen no válido."
            )
        origenes.add(origen)
    return frozenset(origenes)


def _dominio_cors_valido(dominio: str) -> bool:
    try:
        ip_address(dominio)
        return True
    except ValueError:
        pass

    etiquetas = dominio.rstrip(".").split(".")
    return len(dominio) <= 253 and all(
        etiqueta
        and len(etiqueta) <= 63
        and etiqueta[0].isalnum()
        and etiqueta[-1].isalnum()
        and all(caracter.isalnum() or caracter == "-" for caracter in etiqueta)
        for etiqueta in etiquetas
    )


def _validar_configuracion_correo(aplicacion: Flask) -> None:
    backend = aplicacion.config["EMAIL_BACKEND"]
    if backend not in {"desactivado", "consola", "memoria"}:
        raise RuntimeError(
            "EMAIL_BACKEND debe ser «desactivado», «consola» o «memoria»."
        )
    if backend == "desactivado":
        return

    clave = aplicacion.config["EMAIL_VERIFICATION_HMAC_KEY"]
    if not isinstance(clave, str) or len(clave.encode("utf-8")) < 32:
        raise RuntimeError(
            "EMAIL_VERIFICATION_HMAC_KEY debe tener al menos 32 bytes."
        )
    if backend == "consola" and not aplicacion.debug:
        raise RuntimeError("EMAIL_BACKEND=consola solo está permitido en desarrollo.")
    if backend == "memoria" and not aplicacion.testing:
        raise RuntimeError("EMAIL_BACKEND=memoria solo está permitido en pruebas.")

    frontend = aplicacion.config["FRONTEND_URL"]
    try:
        partes = urlsplit(frontend)
        partes.port
    except (TypeError, ValueError) as error:
        raise RuntimeError("FRONTEND_URL debe ser una URL válida.") from error
    if (
        partes.scheme not in {"http", "https"}
        or not _dominio_cors_valido(partes.hostname or "")
        or partes.username is not None
        or partes.password is not None
        or partes.path not in {"", "/"}
        or partes.query
        or partes.fragment
    ):
        raise RuntimeError("FRONTEND_URL debe ser el origen del frontend.")


def create_app(pruebas: bool = False):
    aplicacion = Flask(__name__)
    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)

    from .config import Config

    aplicacion.config.from_object(Config)
    if pruebas:
        aplicacion.config.update(_configuracion_de_pruebas())
    _validar_configuracion_correo(aplicacion)

    aplicacion.config["CORS_ALLOWED_ORIGINS"] = _origenes_cors(
        aplicacion.config["CORS_ALLOWED_ORIGINS"]
    )
    try:
        proxies_confiables = int(aplicacion.config["TRUSTED_PROXY_COUNT"])
    except (TypeError, ValueError) as error:
        raise RuntimeError(
            "TRUSTED_PROXY_COUNT debe ser un entero no negativo."
        ) from error
    if proxies_confiables < 0:
        raise RuntimeError("TRUSTED_PROXY_COUNT debe ser un entero no negativo.")
    if proxies_confiables:
        aplicacion.wsgi_app = ProxyFix(
            aplicacion.wsgi_app,
            x_for=proxies_confiables,
            x_proto=0,
            x_host=0,
            x_port=0,
            x_prefix=0,
        )

    db.init_app(aplicacion)
    migraciones.init_app(aplicacion, db)
    limitador.init_app(aplicacion)
    aplicacion.register_blueprint(api)

    @aplicacion.before_request
    def responder_preflight():
        if request.method == "OPTIONS" and request.headers.get(
            "Access-Control-Request-Method"
        ):
            return "", 204
        return None

    @aplicacion.after_request
    def agregar_cabeceras_cors(respuesta):
        origen = request.headers.get("Origin")
        if origen is None:
            return respuesta

        respuesta.vary.add("Origin")
        if origen not in aplicacion.config["CORS_ALLOWED_ORIGINS"]:
            return respuesta

        respuesta.headers["Access-Control-Allow-Origin"] = origen
        if request.method == "OPTIONS":
            respuesta.headers["Access-Control-Allow-Methods"] = ", ".join(
                _METODOS_CORS
            )
            respuesta.headers["Access-Control-Allow-Headers"] = ", ".join(
                _CABECERAS_CORS
            )
            respuesta.headers["Access-Control-Max-Age"] = _EDAD_MAXIMA_PREFLIGHT
        return respuesta

    @aplicacion.errorhandler(HTTPException)
    def responder_error_http(error):
        mensajes = {
            400: ("peticion_invalida", "La petición no es válida."),
            404: ("no_encontrado", "No se encontró el recurso solicitado."),
            405: (
                "metodo_no_permitido",
                "El método de la petición no está permitido.",
            ),
            413: (
                "peticion_demasiado_grande",
                "El cuerpo de la petición es demasiado grande.",
            ),
            429: (
                "limite_peticiones",
                "Se ha superado el límite de peticiones. Inténtalo más tarde.",
            ),
            503: (
                "servicio_no_disponible",
                "No se pudo completar la petición.",
            ),
        }
        estado = error.code or 500
        codigo, mensaje = mensajes.get(
            estado,
            ("error_peticion", "No se pudo completar la petición."),
        )
        return jsonify(error={"codigo": codigo, "mensaje": mensaje}), estado

    @aplicacion.errorhandler(Exception)
    def responder_error_inesperado(error):
        if isinstance(error, HTTPException):
            return responder_error_http(error)

        db.session.rollback()
        aplicacion.logger.error(
            "tipo=%s referencia=%s",
            type(error).__name__,
            uuid.uuid4().hex,
        )
        return (
            jsonify(
                error={
                    "codigo": "error_interno",
                    "mensaje": "No se pudo completar la petición.",
                }
            ),
            500,
        )

    return aplicacion
