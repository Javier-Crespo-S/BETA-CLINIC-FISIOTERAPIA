const URL_API = import.meta.env.VITE_API_URL?.trim().replace(/\/+$/, "");
const TIEMPO_MAXIMO_MS = 10_000;

const MENSAJES_POR_CODIGO = {
  peticion_invalida: "Revisa los datos e inténtalo de nuevo.",
  parametros_invalidos: "No se pudo consultar la disponibilidad. Revisa los datos.",
  verificacion_no_valida: "El código de verificación no es válido o ha caducado.",
  token_reserva_no_valido:
    "La verificación ya no es válida. Vuelve a verificar tu correo para continuar.",
  seguimiento_requiere_valoracion:
    "Para reservar un seguimiento, primero necesitas una valoración inicial.",
  reserva_no_disponible:
    "Ese hueco ya no está disponible. Actualiza la disponibilidad y elige otro.",
  cita_no_encontrada: "No se encontró una cita con ese código.",
  cita_no_cancelable:
    "Esta cita ya no se puede cancelar online: solo es posible hasta 24 horas antes y mientras siga confirmada.",
  servicio_no_disponible:
    "La reserva online no está disponible ahora.",
  limite_peticiones:
    "Has realizado demasiadas solicitudes. Espera un poco e inténtalo de nuevo.",
  error_interno: "No se pudo completar la petición. Inténtalo más tarde.",
};

const MENSAJES_POR_ESTADO = {
  400: "Revisa los datos e inténtalo de nuevo.",
  404: "No se encontró el recurso solicitado.",
  405: "No se pudo completar la petición.",
  413: "La petición es demasiado grande.",
  429: MENSAJES_POR_CODIGO.limite_peticiones,
  500: MENSAJES_POR_CODIGO.error_interno,
  503: MENSAJES_POR_CODIGO.servicio_no_disponible,
};

export class ErrorApi extends Error {
  constructor(mensaje, estadoHttp = 0, codigo = "error_red", estado = "error") {
    super(mensaje);
    this.name = "ErrorApi";
    this.estadoHttp = estadoHttp;
    this.estado = estado;
    this.codigo = codigo;
  }
}

function crearErrorApi(estadoHttp, codigo, ruta) {
  const rutaBase = ruta.split("?")[0];
  if (
    rutaBase === "/api/huecos" &&
    ["peticion_invalida", "parametros_invalidos"].includes(codigo)
  ) {
    codigo = "parametros_invalidos";
  }

  const codigoReconocido =
    typeof codigo === "string" && Object.hasOwn(MENSAJES_POR_CODIGO, codigo)
      ? codigo
      : undefined;
  const mensaje =
    MENSAJES_POR_CODIGO[codigoReconocido] ??
    MENSAJES_POR_ESTADO[estadoHttp] ??
    "No se pudo completar la petición. Inténtalo de nuevo más tarde.";

  return new ErrorApi(mensaje, estadoHttp, codigoReconocido ?? "error_api");
}

function crearErrorReservaIndeterminada() {
  return new ErrorApi(
    "No se pudo confirmar la reserva. Revisa tu email antes de volver a intentarlo.",
    0,
    "reserva_indeterminada",
    "indeterminado",
  );
}

function crearErrorDeTransporte(ruta, metodo, agotado) {
  if (ruta === "/api/citas" && metodo === "POST") {
    return crearErrorReservaIndeterminada();
  }

  if (agotado) {
    return new ErrorApi(
      "La petición tardó demasiado. Inténtalo de nuevo.",
      0,
      "tiempo_agotado",
    );
  }

  return new ErrorApi(
    "No se pudo conectar con el servicio de reservas. Inténtalo más tarde.",
    0,
    "error_red",
  );
}

async function solicitar(ruta, { metodo = "GET", datos, signal } = {}) {
  if (!URL_API) {
    throw new ErrorApi(
      "El servicio de reservas no está configurado.",
      0,
      "configuracion_api",
    );
  }

  const controlador = new AbortController();
  let tiempoAgotado = false;
  const cancelarPorUsuario = () => controlador.abort();
  if (signal?.aborted) {
    controlador.abort();
  } else {
    signal?.addEventListener("abort", cancelarPorUsuario, { once: true });
  }
  const temporizador = setTimeout(() => {
    tiempoAgotado = true;
    controlador.abort();
  }, TIEMPO_MAXIMO_MS);

  try {
    const respuesta = await fetch(new URL(ruta, `${URL_API}/`), {
      method: metodo,
      credentials: "omit",
      signal: controlador.signal,
      headers: datos === undefined ? undefined : { "Content-Type": "application/json" },
      body: datos === undefined ? undefined : JSON.stringify(datos),
    });
    const resultado = await respuesta.json().catch(() => null);

    if (!respuesta.ok) {
      throw crearErrorApi(respuesta.status, resultado?.error?.codigo, ruta);
    }
    if (resultado === null) {
      if (ruta === "/api/citas" && metodo === "POST") {
        throw crearErrorReservaIndeterminada();
      }
      throw crearErrorApi(respuesta.status, "respuesta_invalida", ruta);
    }
    if (
      ruta === "/api/citas" &&
      metodo === "POST" &&
      ![
        resultado.fecha,
        resultado.hora,
        resultado.tipo,
        resultado.modalidad,
        resultado.estado,
        resultado.codigo_gestion,
      ].every((campo) => typeof campo === "string" && campo.length > 0)
    ) {
      throw crearErrorReservaIndeterminada();
    }

    return resultado;
  } catch (error) {
    if (error instanceof ErrorApi) {
      throw error;
    }
    if (error && typeof error === "object" && error.name === "AbortError") {
      if (signal?.aborted) {
        throw error;
      }
      throw crearErrorDeTransporte(ruta, metodo, tiempoAgotado);
    }
    throw crearErrorDeTransporte(ruta, metodo, false);
  } finally {
    clearTimeout(temporizador);
    signal?.removeEventListener("abort", cancelarPorUsuario);
  }
}

export function obtenerProfesionales({ signal } = {}) {
  return solicitar("/api/profesionales", { signal });
}

export function obtenerTiposSesion({ signal } = {}) {
  return solicitar("/api/tipos-sesion", { signal });
}

export function obtenerHuecos({ profesional_id, tipo_sesion_id, fecha, signal }) {
  const parametros = new URLSearchParams({
    profesional_id: String(profesional_id),
    tipo_sesion_id: String(tipo_sesion_id),
    fecha,
  });
  return solicitar(`/api/huecos?${parametros}`, { signal });
}

export function solicitarVerificacion(email) {
  return solicitar("/api/verificaciones", {
    metodo: "POST",
    datos: { email },
  });
}

export function confirmarVerificacion(email, codigo) {
  return solicitar("/api/verificaciones/confirmar", {
    metodo: "POST",
    datos: { email, codigo },
  });
}

export function reservarCita(datos) {
  return solicitar("/api/citas", { metodo: "POST", datos });
}

export function consultarCita(codigo_gestion, { signal } = {}) {
  return solicitar("/api/citas/consulta", {
    metodo: "POST",
    datos: { codigo_gestion },
    signal,
  });
}

export function cancelarCita(codigo_gestion) {
  return solicitar("/api/citas/cancelacion", {
    metodo: "POST",
    datos: { codigo_gestion },
  });
}