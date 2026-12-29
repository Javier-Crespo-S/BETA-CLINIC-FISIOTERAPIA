from dataclasses import dataclass

from flask import current_app


class ErrorEnvioCorreo(Exception):
    """No se pudo entregar el mensaje mediante el backend configurado."""


@dataclass(frozen=True)
class MensajeCorreo:
    destinatario: str
    asunto: str
    cuerpo: str


def _enviar(mensaje: MensajeCorreo) -> None:
    backend = current_app.config["EMAIL_BACKEND"]
    if backend == "consola":
        print(
            f"Para: {mensaje.destinatario}\n"
            f"Asunto: {mensaje.asunto}\n\n"
            f"{mensaje.cuerpo}"
        )
        return
    if backend == "memoria":
        current_app.extensions.setdefault("mensajes_correo", []).append(mensaje)
        return
    raise ErrorEnvioCorreo("El envío de correo no está disponible.")


def enviar_codigo_verificacion(destinatario: str, codigo: str) -> None:
    _enviar(
        MensajeCorreo(
            destinatario=destinatario,
            asunto="Verifica tu correo electrónico",
            cuerpo=(
                f"Tu código para verificar el correo es {codigo}. "
                "Caduca en 10 minutos."
            ),
        )
    )


def enviar_confirmacion_cita(destinatario: str, enlace: str) -> None:
    _enviar(
        MensajeCorreo(
            destinatario=destinatario,
            asunto="Tu reserva está confirmada",
            cuerpo=f"Tu reserva está confirmada. Gestiona tu cita aquí: {enlace}",
        )
    )


def mensajes_enviados() -> tuple[MensajeCorreo, ...]:
    return tuple(current_app.extensions.get("mensajes_correo", ()))
