from flask import current_app, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()
migraciones = Migrate()


def _respuesta_limite_excedido(_limite):
    respuesta = jsonify(
        error={
            "codigo": "limite_peticiones",
            "mensaje": (
                "Se ha superado el límite de peticiones. Inténtalo más tarde."
            ),
        }
    )
    respuesta.status_code = 429
    return respuesta


limitador = Limiter(
    key_func=get_remote_address,
    default_limits=[lambda: current_app.config["API_DEFAULT_LIMIT"]],
    headers_enabled=False,
    on_breach=_respuesta_limite_excedido,
)


@limitador.request_filter
def es_preflight_cors():
    return request.method == "OPTIONS"
