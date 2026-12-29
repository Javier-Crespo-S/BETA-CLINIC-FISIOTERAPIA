import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from flask_migrate import upgrade
from sqlalchemy import delete, inspect, text

from app import create_app
from app.extensiones import db
from app.models import (
    Bloqueo,
    Cita,
    DisponibilidadSemanal,
    Paciente,
    Profesional,
    TipoSesion,
    VerificacionEmail,
)


_NOMBRE_TIPO_PRUEBA = "tipo inactivo ficticio"
_MODELOS_LIMPIABLES = (
    Cita,
    VerificacionEmail,
    Bloqueo,
    DisponibilidadSemanal,
    Paciente,
    Profesional,
)


load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)


@pytest.fixture(scope="session")
def aplicacion():
    aplicacion = create_app(pruebas=True)
    with aplicacion.app_context():
        ruta_migraciones = Path(aplicacion.root_path).parent / "migrations"
        upgrade(directory=str(ruta_migraciones))
        yield aplicacion
        db.session.remove()
        db.engine.dispose()


def _conteos_de_tablas(aplicacion):
    with aplicacion.app_context():
        nombres_tablas = inspect(db.engine).get_table_names()
        preparar_identificador = db.engine.dialect.identifier_preparer.quote
        with db.engine.connect() as conexion:
            return {
                nombre: conexion.execute(
                    text(
                        "SELECT COUNT(*) FROM "
                        f"{preparar_identificador(nombre)}"
                    )
                ).scalar_one()
                for nombre in nombres_tablas
            }


@pytest.fixture(scope="session", autouse=True)
def verificar_conteos_de_tablas(aplicacion):
    conteos_iniciales = _conteos_de_tablas(aplicacion)
    yield
    conteos_finales = _conteos_de_tablas(aplicacion)
    if conteos_finales != conteos_iniciales:
        diferencias = {
            tabla: {
                "inicial": conteos_iniciales.get(tabla, 0),
                "final": conteos_finales.get(tabla, 0),
            }
            for tabla in conteos_iniciales.keys() | conteos_finales.keys()
            if conteos_iniciales.get(tabla, 0) != conteos_finales.get(tabla, 0)
        }
        pytest.fail(
            f"Los conteos de filas cambiaron durante la suite: {diferencias}"
        )


@pytest.fixture
def contexto_aplicacion(aplicacion):
    with aplicacion.app_context():
        yield
        db.session.remove()


@pytest.fixture(autouse=True)
def limpiar_datos(contexto_aplicacion):
    if "TEST_DATABASE_URL" not in os.environ:
        pytest.fail("Define TEST_DATABASE_URL para ejecutar las pruebas.")

    def limpiar():
        db.session.rollback()
        for modelo in _MODELOS_LIMPIABLES:
            db.session.execute(delete(modelo))
        db.session.execute(
            delete(TipoSesion).where(
                TipoSesion.nombre == _NOMBRE_TIPO_PRUEBA
            )
        )
        db.session.commit()

    limpiar()
    try:
        yield
    finally:
        limpiar()
