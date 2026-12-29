import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta, timezone
from itertools import count
from threading import Barrier
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app import create_app
from app.config import Config
from app.extensiones import db
from app.models import (
    Cita,
    DisponibilidadSemanal,
    Paciente,
    Profesional,
    TipoSesion,
    VerificacionEmail,
)
from app.services.correo import mensajes_enviados


_MADRID = ZoneInfo("Europe/Madrid")
_DIRECCIONES_PRUEBA = count(1)
_CLAVE_HMAC_FICTICIA = "clave-ficticia-de-prueba-sin-secreto-123456"


@pytest.fixture
def cliente(aplicacion):
    cliente = aplicacion.test_client()
    cliente.environ_base["REMOTE_ADDR"] = (
        f"198.51.100.{next(_DIRECCIONES_PRUEBA)}"
    )
    return cliente


@pytest.fixture
def correo_memoria(aplicacion, monkeypatch):
    monkeypatch.setitem(aplicacion.config, "EMAIL_BACKEND", "memoria")
    monkeypatch.setitem(
        aplicacion.config,
        "EMAIL_VERIFICATION_HMAC_KEY",
        _CLAVE_HMAC_FICTICIA,
    )
    monkeypatch.setitem(
        aplicacion.config,
        "FRONTEND_URL",
        "https://tu-frontend.example",
    )
    aplicacion.extensions["mensajes_correo"] = []


@pytest.fixture
def datos_reserva_publica(contexto_aplicacion):
    profesional = Profesional(
        nombre="Profesional ficticio de verificación",
        especialidad="Fisioterapia general",
        activo=True,
    )
    tipos = {
        tipo.nombre: tipo
        for tipo in db.session.scalars(
            select(TipoSesion).where(
                TipoSesion.nombre.in_(("valoración inicial", "seguimiento"))
            )
        ).all()
    }
    fecha = datetime.now(_MADRID).date() + timedelta(days=30)
    inicio = datetime.combine(fecha, time(10, 0), tzinfo=_MADRID)
    db.session.add(profesional)
    db.session.flush()
    db.session.add(
        DisponibilidadSemanal(
            profesional_id=profesional.id,
            dia_semana=fecha.weekday(),
            hora_inicio=time(9, 0),
            hora_fin=time(12, 0),
        )
    )
    db.session.commit()
    return {
        "profesional_id": profesional.id,
        "valoracion_id": tipos["valoración inicial"].id,
        "seguimiento_id": tipos["seguimiento"].id,
        "inicio": inicio,
    }


def _ultimo_codigo(aplicacion):
    with aplicacion.app_context():
        mensaje = mensajes_enviados()[-1]
    coincidencia = re.search(
        r"código para verificar el correo es ([0-9]{6})",
        mensaje.cuerpo,
    )
    assert coincidencia is not None
    return coincidencia.group(1)


def _solicitar_codigo(cliente, aplicacion, email):
    respuesta = cliente.post("/api/verificaciones", json={"email": email})
    return respuesta, _ultimo_codigo(aplicacion)


def _confirmar_codigo(cliente, email, codigo):
    respuesta = cliente.post(
        "/api/verificaciones/confirmar",
        json={"email": email, "codigo": codigo},
    )
    return respuesta


def _datos_cita(datos, token, tipo_sesion_id=None):
    return {
        "token_reserva": token,
        "nombre": "Paciente ficticio de reserva",
        "telefono": "600000001",
        "tipo_sesion_id": tipo_sesion_id or datos["valoracion_id"],
        "profesional_id": datos["profesional_id"],
        "inicio": datos["inicio"].isoformat(),
    }


def _obtener_token(cliente, aplicacion, email):
    _respuesta, codigo = _solicitar_codigo(cliente, aplicacion, email)
    respuesta = _confirmar_codigo(cliente, email, codigo)
    assert respuesta.status_code == 200
    return codigo, respuesta.get_json()["token_reserva"]


def _respuesta_token_invalido():
    return {
        "error": {
            "codigo": "token_reserva_no_valido",
            "mensaje": "No se pudo validar la reserva.",
        }
    }


def _respuesta_codigo_invalido():
    return {
        "error": {
            "codigo": "verificacion_no_valida",
            "mensaje": "No se pudo verificar el correo.",
        }
    }


def test_flujo_completo_verifica_y_reserva_sin_guardar_secretos_en_claro(
    cliente,
    aplicacion,
    correo_memoria,
    datos_reserva_publica,
    contexto_aplicacion,
):
    email = "reserva-ficticia@example.invalid"
    respuesta_solicitud, codigo = _solicitar_codigo(
        cliente, aplicacion, email
    )

    assert respuesta_solicitud.status_code == 202
    verificacion = db.session.scalar(
        select(VerificacionEmail).where(VerificacionEmail.email == email)
    )
    assert verificacion is not None
    assert verificacion.codigo_hmac != codigo
    assert len(verificacion.codigo_hmac) == 64

    respuesta_confirmacion = _confirmar_codigo(cliente, email, codigo)
    assert respuesta_confirmacion.status_code == 200
    token = respuesta_confirmacion.get_json()["token_reserva"]
    verificacion = db.session.scalar(
        select(VerificacionEmail).where(VerificacionEmail.email == email)
    )
    assert verificacion.hash_token_reserva != token
    assert len(verificacion.hash_token_reserva) == 64

    respuesta_reserva = cliente.post(
        "/api/citas",
        json=_datos_cita(datos_reserva_publica, token),
    )

    assert respuesta_reserva.status_code == 201
    datos_publicos = respuesta_reserva.get_json()
    assert set(datos_publicos) == {
        "fecha",
        "hora",
        "tipo",
        "modalidad",
        "estado",
        "codigo_gestion",
    }
    assert datos_publicos["estado"] == "confirmada"
    assert datos_publicos["tipo"] == "valoración inicial"
    assert datos_publicos["codigo_gestion"]
    paciente = db.session.scalar(
        select(Paciente).where(Paciente.email == email)
    )
    assert paciente is not None
    assert paciente.email_verificado is True
    assert verificacion.token_consumido_en is not None

    with aplicacion.app_context():
        mensajes = mensajes_enviados()
    assert len(mensajes) == 2
    assert (
        "https://tu-frontend.example/cita#"
        + datos_publicos["codigo_gestion"]
    ) in mensajes[-1].cuerpo
    assert "valoración inicial" not in mensajes[-1].cuerpo
    assert email not in respuesta_reserva.get_data(as_text=True)
    assert token not in str(verificacion.hash_token_reserva)


def test_solicitud_responde_igual_para_email_existente_e_inexistente(
    cliente,
    aplicacion,
    correo_memoria,
    contexto_aplicacion,
):
    email_existente = "existente-ficticio@example.invalid"
    db.session.add(
        Paciente(
            nombre="Paciente previo ficticio",
            email=email_existente,
            telefono="600000002",
            email_verificado=False,
        )
    )
    db.session.commit()

    existente = cliente.post(
        "/api/verificaciones",
        json={"email": email_existente},
    )
    inexistente = cliente.post(
        "/api/verificaciones",
        json={"email": "nuevo-ficticio@example.invalid"},
    )

    assert existente.status_code == inexistente.status_code == 202
    assert existente.get_json() == inexistente.get_json()
    assert email_existente not in existente.get_data(as_text=True)


def test_codigo_incorrecto_caducado_y_agotado_comparten_error_generico(
    cliente,
    aplicacion,
    correo_memoria,
    contexto_aplicacion,
):
    email_incorrecto = "incorrecto@example.invalid"
    _, codigo_incorrecto = _solicitar_codigo(
        cliente, aplicacion, email_incorrecto
    )
    codigo_distinto = (
        "000000" if codigo_incorrecto != "000000" else "000001"
    )
    respuesta_incorrecta = _confirmar_codigo(
        cliente, email_incorrecto, codigo_distinto
    )

    email_caducado = "caducado@example.invalid"
    _, codigo_caducado = _solicitar_codigo(
        cliente, aplicacion, email_caducado
    )
    fila_caducada = db.session.scalar(
        select(VerificacionEmail).where(
            VerificacionEmail.email == email_caducado
        )
    )
    fila_caducada.codigo_expira_en = datetime.now(timezone.utc) - timedelta(
        seconds=1
    )
    db.session.commit()
    respuesta_caducada = _confirmar_codigo(
        cliente, email_caducado, codigo_caducado
    )

    email_agotado = "agotado@example.invalid"
    _, codigo_agotado = _solicitar_codigo(
        cliente, aplicacion, email_agotado
    )
    codigo_distinto = "000000" if codigo_agotado != "000000" else "000001"
    for _ in range(5):
        respuesta_agotada = _confirmar_codigo(
            cliente,
            email_agotado,
            codigo_distinto,
        )
    respuesta_correcta_tras_agotar = _confirmar_codigo(
        cliente,
        email_agotado,
        codigo_agotado,
    )

    respuestas = (
        respuesta_incorrecta,
        respuesta_caducada,
        respuesta_agotada,
        respuesta_correcta_tras_agotar,
    )
    assert all(respuesta.status_code == 400 for respuesta in respuestas)
    assert all(
        respuesta.get_json() == _respuesta_codigo_invalido()
        for respuesta in respuestas
    )


def test_codigo_correcto_es_de_un_solo_uso(
    cliente,
    aplicacion,
    correo_memoria,
):
    email = "un-solo-uso@example.invalid"
    _, codigo = _solicitar_codigo(cliente, aplicacion, email)

    valida = _confirmar_codigo(cliente, email, codigo)
    repetida = _confirmar_codigo(cliente, email, codigo)

    assert valida.status_code == 200
    assert repetida.status_code == 400
    assert repetida.get_json() == _respuesta_codigo_invalido()


def test_nueva_solicitud_invalida_codigo_anterior_y_respeta_60_segundos(
    cliente,
    aplicacion,
    correo_memoria,
    monkeypatch,
    contexto_aplicacion,
):
    codigos = iter((111111, 222222))
    monkeypatch.setattr(
        "app.services.verificaciones._generar_codigo",
        lambda: f"{next(codigos):06d}",
    )
    email = "renovacion@example.invalid"
    primera, codigo_anterior = _solicitar_codigo(
        cliente, aplicacion, email
    )
    assert primera.status_code == 202

    durante_espera = cliente.post(
        "/api/verificaciones",
        json={"email": email},
    )
    assert durante_espera.status_code == 202
    with aplicacion.app_context():
        assert len(mensajes_enviados()) == 1

    fila = db.session.scalar(
        select(VerificacionEmail).where(VerificacionEmail.email == email)
    )
    fila.solicitado_en -= timedelta(seconds=61)
    db.session.commit()
    nueva, codigo_nuevo = _solicitar_codigo(cliente, aplicacion, email)
    assert nueva.status_code == 202

    anterior_invalido = _confirmar_codigo(
        cliente,
        email,
        codigo_anterior,
    )
    nuevo_valido = _confirmar_codigo(cliente, email, codigo_nuevo)
    assert anterior_invalido.status_code == 400
    assert anterior_invalido.get_json() == _respuesta_codigo_invalido()
    assert nuevo_valido.status_code == 200
    with aplicacion.app_context():
        assert len(mensajes_enviados()) == 2


def test_token_caducado_usado_o_asociado_a_otro_email_tiene_error_igual(
    cliente,
    aplicacion,
    correo_memoria,
    datos_reserva_publica,
    contexto_aplicacion,
):
    _, token_usado = _obtener_token(
        cliente,
        aplicacion,
        "token-usado@example.invalid",
    )
    datos_usado = _datos_cita(datos_reserva_publica, token_usado)
    respuesta_correcta = cliente.post("/api/citas", json=datos_usado)
    respuesta_usado = cliente.post("/api/citas", json=datos_usado)

    _, token_caducado = _obtener_token(
        cliente,
        aplicacion,
        "token-caducado@example.invalid",
    )
    fila_caducada = db.session.scalar(
        select(VerificacionEmail).where(
            VerificacionEmail.email == "token-caducado@example.invalid"
        )
    )
    fila_caducada.token_expira_en = datetime.now(timezone.utc) - timedelta(
        seconds=1
    )
    db.session.commit()
    respuesta_caducado = cliente.post(
        "/api/citas",
        json=_datos_cita(datos_reserva_publica, token_caducado),
    )

    _, token_vinculado = _obtener_token(
        cliente,
        aplicacion,
        "token-vinculado@example.invalid",
    )
    datos_otro_email = _datos_cita(datos_reserva_publica, token_vinculado)
    datos_otro_email["email"] = "otro-email@example.invalid"
    respuesta_otro_email = cliente.post("/api/citas", json=datos_otro_email)

    assert respuesta_correcta.status_code == 201
    respuestas_error = (
        respuesta_usado,
        respuesta_caducado,
        respuesta_otro_email,
    )
    assert all(respuesta.status_code == 400 for respuesta in respuestas_error)
    assert all(
        respuesta.get_json() == _respuesta_token_invalido()
        for respuesta in respuestas_error
    )


def test_dos_reservas_simultaneas_con_el_mismo_token_solo_crean_una(
    aplicacion,
    correo_memoria,
    datos_reserva_publica,
):
    cliente_inicial = aplicacion.test_client()
    cliente_inicial.environ_base["REMOTE_ADDR"] = "198.51.100.200"
    _, token = _obtener_token(
        cliente_inicial,
        aplicacion,
        "concurrencia@example.invalid",
    )
    datos = _datos_cita(datos_reserva_publica, token)
    barrera = Barrier(2)

    def reservar(direccion):
        cliente_thread = aplicacion.test_client()
        cliente_thread.environ_base["REMOTE_ADDR"] = direccion
        barrera.wait(timeout=10)
        return cliente_thread.post("/api/citas", json=datos)

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        respuestas = list(
            ejecutor.map(
                reservar,
                ("198.51.100.201", "198.51.100.202"),
            )
        )

    assert sorted(respuesta.status_code for respuesta in respuestas) == [
        201,
        400,
    ]
    error = next(respuesta for respuesta in respuestas if respuesta.status_code == 400)
    assert error.get_json() == _respuesta_token_invalido()


def test_seguimiento_sin_valoracion_realizada_sigue_rechazado(
    cliente,
    aplicacion,
    correo_memoria,
    datos_reserva_publica,
    contexto_aplicacion,
):
    _, token = _obtener_token(
        cliente,
        aplicacion,
        "seguimiento@example.invalid",
    )

    respuesta = cliente.post(
        "/api/citas",
        json=_datos_cita(
            datos_reserva_publica,
            token,
            datos_reserva_publica["seguimiento_id"],
        ),
    )

    assert respuesta.status_code == 400
    assert respuesta.get_json()["error"]["codigo"] == (
        "seguimiento_requiere_valoracion"
    )
    assert db.session.scalar(select(Cita)) is None


def test_no_hay_emails_codigos_ni_tokens_en_logs_ni_errores(
    cliente,
    aplicacion,
    correo_memoria,
    caplog,
):
    email = "marcador-email@example.invalid"
    _, codigo = _solicitar_codigo(cliente, aplicacion, email)
    token_falso = "marcador-token-no-valido-1234567890"
    valores_privados = (email, codigo, token_falso)

    with caplog.at_level(logging.DEBUG):
        respuesta_codigo = _confirmar_codigo(
            cliente,
            email,
            "999999" if codigo != "999999" else "999998",
        )
        respuesta_token = cliente.post(
            "/api/citas",
            json={
                "token_reserva": token_falso,
                "nombre": "Marcador nombre privado",
                "telefono": "Marcador teléfono privado",
                "tipo_sesion_id": 1,
                "profesional_id": 1,
                "inicio": "2030-01-01T10:00:00+01:00",
            },
        )

    salida = (
        respuesta_codigo.get_data(as_text=True)
        + respuesta_token.get_data(as_text=True)
        + caplog.text
    )
    assert respuesta_codigo.get_json() == _respuesta_codigo_invalido()
    assert respuesta_token.get_json() == _respuesta_token_invalido()
    assert all(valor not in salida for valor in valores_privados)
    assert "Marcador nombre privado" not in salida
    assert "Marcador teléfono privado" not in salida


def test_backend_desactivado_responde_503_generico(
    cliente,
    aplicacion,
    monkeypatch,
):
    monkeypatch.setitem(aplicacion.config, "EMAIL_BACKEND", "desactivado")
    solicitudes = (
        cliente.post("/api/verificaciones", json={"email": "no@example.invalid"}),
        cliente.post(
            "/api/verificaciones/confirmar",
            json={"email": "no@example.invalid", "codigo": "123456"},
        ),
        cliente.post("/api/citas", json={}),
    )

    assert all(respuesta.status_code == 503 for respuesta in solicitudes)
    assert all(
        respuesta.get_json() == solicitudes[0].get_json()
        for respuesta in solicitudes
    )
    assert solicitudes[0].get_json() == {
        "error": {
            "codigo": "servicio_no_disponible",
            "mensaje": "No se pudo completar la petición.",
        }
    }


def test_backend_activo_sin_clave_hmac_impide_arrancar(monkeypatch):
    monkeypatch.setattr(Config, "EMAIL_BACKEND", "consola")
    monkeypatch.setattr(Config, "EMAIL_VERIFICATION_HMAC_KEY", "")
    monkeypatch.setattr(Config, "FRONTEND_URL", "https://tu-frontend.example")
    monkeypatch.setattr(Config, "DEBUG", True)

    with pytest.raises(RuntimeError, match="EMAIL_VERIFICATION_HMAC_KEY"):
        create_app()


def test_configuracion_de_pruebas_ignora_correo_del_entorno(monkeypatch):
    monkeypatch.setenv("EMAIL_BACKEND", "consola")
    monkeypatch.setenv("EMAIL_VERIFICATION_HMAC_KEY", "invalida")
    monkeypatch.setattr(Config, "EMAIL_BACKEND", "consola")
    monkeypatch.setattr(Config, "EMAIL_VERIFICATION_HMAC_KEY", "invalida")

    aplicacion_pruebas = create_app(pruebas=True)

    assert aplicacion_pruebas.config["EMAIL_BACKEND"] == "memoria"
    assert len(
        aplicacion_pruebas.config["EMAIL_VERIFICATION_HMAC_KEY"].encode("utf-8")
    ) >= 32
    assert aplicacion_pruebas.config["EMAIL_VERIFICATION_HMAC_KEY"] != "invalida"
    assert aplicacion_pruebas.config["FRONTEND_URL"] == "https://tu-frontend.example"


def test_endpoints_nuevos_rechazan_el_parametro_ahora(
    cliente,
    aplicacion,
    correo_memoria,
    datos_reserva_publica,
):
    solicitud = cliente.post(
        "/api/verificaciones",
        json={
            "email": "ahora@example.invalid",
            "ahora": "2030-01-01T00:00:00+01:00",
        },
    )
    assert solicitud.status_code == 400
    confirmacion = cliente.post(
        "/api/verificaciones/confirmar",
        json={
            "email": "ahora@example.invalid",
            "codigo": "123456",
            "ahora": "2030-01-01T00:00:00+01:00",
        },
    )
    assert confirmacion.status_code == 400
    assert confirmacion.get_json() == _respuesta_codigo_invalido()

    _, token = _obtener_token(
        cliente,
        aplicacion,
        "ahora-reserva@example.invalid",
    )
    respuesta = cliente.post(
        "/api/citas",
        json={
            **_datos_cita(datos_reserva_publica, token),
            "ahora": "2030-01-01T00:00:00+01:00",
        },
    )
    assert respuesta.status_code == 400
    assert respuesta.get_json()["error"]["codigo"] == "peticion_invalida"
