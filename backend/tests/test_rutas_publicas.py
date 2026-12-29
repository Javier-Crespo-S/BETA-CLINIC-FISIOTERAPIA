import hashlib
import logging
from datetime import datetime, time, timedelta, timezone
from itertools import count
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select

from app import _origenes_cors, create_app
from app.config import Config
from app.extensiones import db
from app.models import (
    Cita,
    DisponibilidadSemanal,
    Paciente,
    Profesional,
    TipoSesion,
)


_MADRID = ZoneInfo("Europe/Madrid")
_CODIGO_GESTION = "codigo-ficticio-de-prueba"
_ORIGEN = "https://tu-frontend.example"
_DIRECCIONES_PRUEBA = count(1)


@pytest.fixture
def cliente(aplicacion):
    cliente = aplicacion.test_client()
    cliente.environ_base["REMOTE_ADDR"] = (
        f"192.0.2.{next(_DIRECCIONES_PRUEBA)}"
    )
    return cliente


@pytest.fixture
def datos_api(contexto_aplicacion):
    profesional = Profesional(
        nombre="Profesional ficticio API",
        especialidad="Fisioterapia general",
        activo=True,
    )
    paciente = Paciente(
        nombre="Paciente ficticio API",
        email="api@example.invalid",
        telefono="600000000",
        email_verificado=True,
    )
    tipo_sesion = db.session.scalar(
        select(TipoSesion).where(TipoSesion.nombre == "seguimiento")
    )
    assert tipo_sesion is not None

    fecha_huecos = datetime.now(_MADRID).date() + timedelta(days=14)
    fecha_cita = datetime.now(_MADRID).date() + timedelta(days=30)
    inicio = datetime.combine(fecha_cita, time(10, 0), tzinfo=_MADRID)
    db.session.add_all((profesional, paciente))
    db.session.flush()
    db.session.add(
        DisponibilidadSemanal(
            profesional_id=profesional.id,
            dia_semana=fecha_huecos.weekday(),
            hora_inicio=time(9, 0),
            hora_fin=time(12, 0),
        )
    )
    cita = Cita(
        profesional_id=profesional.id,
        paciente_id=paciente.id,
        tipo_sesion_id=tipo_sesion.id,
        inicio=inicio.astimezone(timezone.utc),
        fin=(inicio + timedelta(minutes=30)).astimezone(timezone.utc),
        modalidad="presencial",
        estado="confirmada",
        hash_codigo_gestion=hashlib.sha256(
            _CODIGO_GESTION.encode("utf-8")
        ).hexdigest(),
    )
    db.session.add(cita)
    db.session.commit()
    return {
        "profesional_id": profesional.id,
        "tipo_sesion_id": tipo_sesion.id,
        "fecha_huecos": fecha_huecos.isoformat(),
        "fecha_cita": fecha_cita.isoformat(),
        "cita": cita,
    }


def test_lista_solo_profesionales_activos_y_campos_permitidos(
    cliente, datos_api, contexto_aplicacion
):
    inactivo = Profesional(
        nombre="Profesional inactivo ficticio",
        especialidad="Especialidad ficticia",
        activo=False,
    )
    db.session.add(inactivo)
    db.session.commit()

    respuesta = cliente.get("/api/profesionales")

    assert respuesta.status_code == 200
    profesionales = respuesta.get_json()["profesionales"]
    assert profesionales == [
        {
            "id": datos_api["profesional_id"],
            "nombre": "Profesional ficticio API",
            "especialidad": "Fisioterapia general",
        }
    ]


def test_lista_solo_tipos_de_sesion_activos_y_campos_permitidos(
    cliente, contexto_aplicacion
):
    inactivo = TipoSesion(
        nombre="tipo inactivo ficticio",
        duracion_minutos=30,
        activo=False,
    )
    db.session.add(inactivo)
    db.session.commit()

    respuesta = cliente.get("/api/tipos-sesion")

    assert respuesta.status_code == 200
    tipos = respuesta.get_json()["tipos_sesion"]
    assert tipos
    assert all(
        set(tipo) == {"id", "nombre", "duracion_minutos"}
        for tipo in tipos
    )
    assert all(tipo["id"] != inactivo.id for tipo in tipos)


def test_huecos_libres_se_devuelven_en_iso_con_huso_horario(
    cliente, datos_api
):
    respuesta = cliente.get(
        "/api/huecos",
        query_string={
            "profesional_id": datos_api["profesional_id"],
            "tipo_sesion_id": datos_api["tipo_sesion_id"],
            "fecha": datos_api["fecha_huecos"],
        },
    )

    assert respuesta.status_code == 200
    huecos = respuesta.get_json()["huecos"]
    assert huecos
    for hueco in huecos:
        inicio = datetime.fromisoformat(hueco["inicio"])
        fin = datetime.fromisoformat(hueco["fin"])
        assert inicio.tzinfo is not None
        assert fin.tzinfo is not None
        assert inicio.date().isoformat() == datos_api["fecha_huecos"]


def test_no_se_acepta_el_parametro_ahora_en_la_peticion(cliente, datos_api):
    respuesta = cliente.get(
        "/api/huecos",
        query_string={
            "profesional_id": datos_api["profesional_id"],
            "tipo_sesion_id": datos_api["tipo_sesion_id"],
            "fecha": datos_api["fecha_huecos"],
            "ahora": "2030-01-01T00:00:00+01:00",
        },
    )

    assert respuesta.status_code == 400
    assert respuesta.get_json() == {
        "error": {
            "codigo": "peticion_invalida",
            "mensaje": "Los datos de la petición no son válidos.",
        }
    }
    respuesta_cancelacion = cliente.post(
        "/api/citas/cancelacion",
        json={
            "codigo_gestion": _CODIGO_GESTION,
            "ahora": "2030-01-01T00:00:00+01:00",
        },
    )
    assert respuesta_cancelacion.status_code == 400


def test_consulta_de_cita_solo_devuelve_los_cinco_campos_permitidos(
    cliente, datos_api
):
    respuesta = cliente.post(
        "/api/citas/consulta",
        json={"codigo_gestion": _CODIGO_GESTION},
    )

    assert respuesta.status_code == 200
    assert set(respuesta.get_json()) == {
        "fecha",
        "hora",
        "tipo",
        "modalidad",
        "estado",
    }
    assert respuesta.get_json() == {
        "fecha": datos_api["fecha_cita"],
        "hora": "10:00",
        "tipo": "seguimiento",
        "modalidad": "presencial",
        "estado": "confirmada",
    }


def test_cancelacion_correcta_devuelve_solo_los_cinco_campos(
    cliente, datos_api
):
    respuesta = cliente.post(
        "/api/citas/cancelacion",
        json={"codigo_gestion": _CODIGO_GESTION},
    )

    assert respuesta.status_code == 200
    assert set(respuesta.get_json()) == {
        "fecha",
        "hora",
        "tipo",
        "modalidad",
        "estado",
    }
    assert respuesta.get_json()["estado"] == "cancelada"


@pytest.mark.parametrize(
    ("cuerpo", "valor_enviado"),
    (
        (
            {"codigo_gestion": "codigo-ficticio", "campo_extra": "ECO_EXTRA"},
            "ECO_EXTRA",
        ),
        ({"codigo_gestion": 123456}, "123456"),
        ({"codigo_gestion": "X" * 300}, "X" * 100),
    ),
)
def test_validacion_de_codigo_no_revela_datos(cliente, cuerpo, valor_enviado):
    respuesta = cliente.post("/api/citas/consulta", json=cuerpo)

    assert respuesta.status_code in {400, 404}
    assert valor_enviado not in respuesta.get_data(as_text=True)


@pytest.mark.parametrize(
    "ruta",
    ("/api/citas/consulta", "/api/citas/cancelacion"),
)
def test_codigo_mal_formado_e_inexistente_tienen_respuesta_identica(
    cliente, ruta
):
    inexistente = cliente.post(
        ruta,
        json={"codigo_gestion": "codigo-inexistente-ficticio"},
    )
    mal_formado = cliente.post(
        ruta,
        json={"codigo_gestion": "codigo con espacios ECO_CODIGO"},
    )
    demasiado_largo = cliente.post(
        ruta,
        json={"codigo_gestion": "X" * 300},
    )
    ausente = cliente.post(ruta, json={})

    assert (
        inexistente.status_code
        == mal_formado.status_code
        == demasiado_largo.status_code
        == ausente.status_code
    )
    assert (
        inexistente.get_json()
        == mal_formado.get_json()
        == demasiado_largo.get_json()
        == ausente.get_json()
    )
    assert "ECO_CODIGO" not in mal_formado.get_data(as_text=True)
    assert "X" * 100 not in demasiado_largo.get_data(as_text=True)


def test_campos_desconocidos_y_tipos_incorrectos_no_se_revelan(
    cliente, datos_api
):
    respuesta_extra = cliente.get(
        "/api/huecos",
        query_string={
            "profesional_id": datos_api["profesional_id"],
            "tipo_sesion_id": datos_api["tipo_sesion_id"],
            "fecha": datos_api["fecha_huecos"],
            "desconocido": "ECO_CAMPO",
        },
    )
    respuesta_tipo = cliente.get(
        "/api/huecos",
        query_string={
            "profesional_id": "TIPO_INCORRECTO",
            "tipo_sesion_id": datos_api["tipo_sesion_id"],
            "fecha": datos_api["fecha_huecos"],
        },
    )
    respuesta_larga = cliente.get(
        "/api/huecos",
        query_string={
            "profesional_id": "9" * 100,
            "tipo_sesion_id": datos_api["tipo_sesion_id"],
            "fecha": datos_api["fecha_huecos"],
        },
    )

    for respuesta in (respuesta_extra, respuesta_tipo, respuesta_larga):
        assert respuesta.status_code == 400
        assert respuesta.get_json()["error"]["codigo"] == "peticion_invalida"
    assert "ECO_CAMPO" not in respuesta_extra.get_data(as_text=True)
    assert "TIPO_INCORRECTO" not in respuesta_tipo.get_data(as_text=True)
    assert "9" * 100 not in respuesta_larga.get_data(as_text=True)


def test_no_hay_rutas_que_incluyan_codigo_de_gestion(aplicacion, cliente):
    rutas = [regla.rule for regla in aplicacion.url_map.iter_rules()]

    assert all("codigo" not in ruta.lower() for ruta in rutas)
    respuesta = cliente.get("/api/citas/consulta")
    assert respuesta.status_code == 405
    assert respuesta.get_json() == {
        "error": {
            "codigo": "metodo_no_permitido",
            "mensaje": "El método de la petición no está permitido.",
        }
    }


def test_sqlalchemy_oculta_parametros(aplicacion):
    assert aplicacion.config["SQLALCHEMY_ENGINE_OPTIONS"] == {
        "hide_parameters": True
    }


def test_limite_del_cuerpo_devuelve_error_generico(cliente):
    cuerpo = b'{"codigo_gestion":"' + (b"x" * (16 * 1024)) + b'"}'

    respuesta = cliente.post(
        "/api/citas/consulta",
        data=cuerpo,
        content_type="application/json",
    )

    assert respuesta.status_code == 413
    assert respuesta.get_json() == {
        "error": {
            "codigo": "peticion_demasiado_grande",
            "mensaje": "El cuerpo de la petición es demasiado grande.",
        }
    }


def test_origen_cors_permitido_recibe_cabeceras(
    aplicacion, cliente, monkeypatch
):
    monkeypatch.setitem(
        aplicacion.config,
        "CORS_ALLOWED_ORIGINS",
        frozenset({_ORIGEN}),
    )

    respuesta = cliente.get(
        "/api/profesionales",
        headers={"Origin": _ORIGEN},
    )

    assert respuesta.headers["Access-Control-Allow-Origin"] == _ORIGEN
    assert "Origin" in respuesta.vary
    assert "Access-Control-Allow-Credentials" not in respuesta.headers


def test_origen_cors_no_permitido_no_recibe_cabeceras_cors(
    aplicacion, cliente, monkeypatch
):
    monkeypatch.setitem(
        aplicacion.config,
        "CORS_ALLOWED_ORIGINS",
        frozenset({_ORIGEN}),
    )

    respuesta = cliente.get(
        "/api/profesionales",
        headers={"Origin": "https://otro-frontend.example"},
    )

    assert "Origin" in respuesta.vary
    assert not any(
        nombre.lower().startswith("access-control-")
        for nombre, _valor in respuesta.headers
    )


def test_preflight_cors_devuelve_204_y_no_habilita_credenciales(
    aplicacion, cliente, monkeypatch
):
    monkeypatch.setitem(
        aplicacion.config,
        "CORS_ALLOWED_ORIGINS",
        frozenset({_ORIGEN}),
    )

    respuesta = cliente.options(
        "/api/citas/consulta",
        headers={
            "Origin": _ORIGEN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )

    assert respuesta.status_code == 204
    assert respuesta.headers["Access-Control-Allow-Origin"] == _ORIGEN
    assert respuesta.headers["Access-Control-Allow-Methods"] == "GET, POST, OPTIONS"
    assert respuesta.headers["Access-Control-Allow-Headers"] == "Content-Type"
    assert respuesta.headers["Access-Control-Max-Age"] == "600"
    assert "Access-Control-Allow-Credentials" not in respuesta.headers


@pytest.mark.parametrize(
    "origen",
    (
        "*",
        "null",
        "https://*.vercel.app",
        "https://tu-frontend.example/",
        "tu-frontend.example",
    ),
)
def test_validador_cors_rechaza_origenes_invalidos(origen):
    with pytest.raises(RuntimeError):
        _origenes_cors(origen)


def test_limite_de_gestion_responde_429_y_preflight_no_consumen_cuota(
    cliente,
):
    direccion = "203.0.113.88"
    cliente.environ_base["REMOTE_ADDR"] = direccion
    encabezados = {
        "Origin": _ORIGEN,
        "Access-Control-Request-Method": "POST",
    }
    for _ in range(15):
        preflight = cliente.options(
            "/api/citas/consulta",
            headers=encabezados,
        )
        assert preflight.status_code == 204

    rutas_gestion = (
        "/api/citas/consulta",
        "/api/citas/cancelacion",
    )
    for indice in range(10):
        respuesta = cliente.post(
            rutas_gestion[indice % len(rutas_gestion)],
            json={"codigo_gestion": "codigo-inexistente-rate-limit"},
        )
        assert respuesta.status_code == 404

    limitada = cliente.post(
        "/api/citas/cancelacion",
        json={"codigo_gestion": "codigo-inexistente-rate-limit"},
    )

    assert limitada.status_code == 429
    assert limitada.get_json() == {
        "error": {
            "codigo": "limite_peticiones",
            "mensaje": (
                "Se ha superado el límite de peticiones. Inténtalo más tarde."
            ),
        }
    }


def test_valores_personales_no_aparecen_en_logs_ni_en_respuesta(
    cliente, caplog
):
    valores_ficticios = (
        "ECO_CODIGO_PERSONAL",
        "ECO_NOMBRE_PERSONAL",
        "ECO_EMAIL_PERSONAL",
        "ECO_TELEFONO_PERSONAL",
    )
    with caplog.at_level(logging.DEBUG):
        respuesta = cliente.post(
            "/api/citas/consulta",
            json={
                "codigo_gestion": valores_ficticios[0],
                "nombre": valores_ficticios[1],
                "email": valores_ficticios[2],
                "telefono": valores_ficticios[3],
            },
        )

    salida = respuesta.get_data(as_text=True) + caplog.text
    assert respuesta.status_code == 400
    assert all(valor not in salida for valor in valores_ficticios)


def test_integrity_error_no_expone_valores_en_respuesta_ni_logs(caplog):
    aplicacion_temporal = create_app(pruebas=True)
    email_privado = "marcador-privado@example.invalid"

    def provocar_integrity_error():
        db.session.add(
            Paciente(
                nombre="Paciente ficticio de privacidad",
                email=email_privado,
                telefono="600000009",
                email_verificado=False,
            )
        )
        db.session.flush()
        db.session.add(
            Paciente(
                nombre="Paciente ficticio duplicado",
                email=email_privado,
                telefono="600000010",
                email_verificado=False,
            )
        )
        db.session.flush()
        return "No se provocó el error esperado."

    aplicacion_temporal.add_url_rule(
        "/__test__/error-integridad",
        endpoint="provocar_integrity_error_privacidad",
        view_func=provocar_integrity_error,
        methods=["POST"],
    )

    with caplog.at_level(logging.ERROR):
        respuesta = aplicacion_temporal.test_client().post(
            "/__test__/error-integridad"
        )

    salida = respuesta.get_data(as_text=True) + caplog.text
    assert respuesta.status_code == 500
    assert respuesta.get_json() == {
        "error": {
            "codigo": "error_interno",
            "mensaje": "No se pudo completar la petición.",
        }
    }
    assert email_privado not in salida
    assert any("IntegrityError" in registro.getMessage() for registro in caplog.records)
    assert all(registro.exc_info is None for registro in caplog.records)
    with aplicacion_temporal.app_context():
        filas_tras_rollback = db.session.scalar(
            select(func.count())
            .select_from(Paciente)
            .where(Paciente.email == email_privado)
        )
    assert filas_tras_rollback == 0


def test_aplicacion_real_no_contiene_ruta_temporal_de_integrity_error(
    monkeypatch,
):
    monkeypatch.setattr(Config, "EMAIL_BACKEND", "desactivado")
    aplicacion_real = create_app()

    assert all(
        regla.rule != "/__test__/error-integridad"
        for regla in aplicacion_real.url_map.iter_rules()
    )
