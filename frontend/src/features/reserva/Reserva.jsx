import { useEffect, useReducer, useRef } from "react";
import {
  confirmarVerificacion,
  obtenerHuecos,
  obtenerProfesionales,
  obtenerTiposSesion,
  reservarCita,
  solicitarVerificacion,
} from "../../api/cliente.js";
import { formatearCitaMadrid } from "../../api/fecha-hora.js";
import {
  PasoContacto,
  PasoFechaHora,
  PasoTipoSesion,
  PasoVerificacion,
  ReservaIndeterminada,
  ResultadoReserva,
} from "./Pasos.jsx";
import estilos from "./Reserva.module.css";

const ZONA_MADRID = "Europe/Madrid";
const CADUCIDAD_TOKEN_MS = 15 * 60 * 1000;
const FORMATO_HORA_MADRID = new Intl.DateTimeFormat("es-ES", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: ZONA_MADRID,
});

function fechaMadrid() {
  const partes = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", {
      day: "2-digit",
      month: "2-digit",
      timeZone: ZONA_MADRID,
      year: "numeric",
    })
      .formatToParts(new Date())
      .map(({ type, value }) => [type, value]),
  );
  return `${partes.year}-${partes.month}-${partes.day}`;
}

function sumarDias(fecha, dias) {
  const [anio, mes, dia] = fecha.split("-").map(Number);
  const fechaCalculada = new Date(Date.UTC(anio, mes - 1, dia + dias));
  return [
    fechaCalculada.getUTCFullYear(),
    String(fechaCalculada.getUTCMonth() + 1).padStart(2, "0"),
    String(fechaCalculada.getUTCDate()).padStart(2, "0"),
  ].join("-");
}

const fechaInicial = fechaMadrid();

function crearEstadoInicial() {
  return {
    vista: "flujo",
    paso: 1,
    cargaCatalogos: "cargando",
    errorCatalogos: "",
    reintentoCatalogos: 0,
    tipos: [],
    profesionales: [],
    tipoSesionId: "",
    profesionalId: "",
    fecha: fechaInicial,
    huecos: [],
    estadoHuecos: "inactivo",
    errorHuecos: "",
    avisoReserva: "",
    reintentoHuecos: 0,
    horaSeleccionada: "",
    email: "",
    codigo: "",
    mensajeVerificacion: false,
    segundosReenvio: 0,
    tokenReserva: "",
    tokenObtenidoEn: 0,
    nombre: "",
    telefono: "",
    enviando: false,
    error: "",
    codigoError: "",
    errorHttp: 0,
    cita: null,
    codigoGestion: "",
    errorCopiado: false,
  };
}

function reductor(estado, accion) {
  switch (accion.tipo) {
    case "CATALOGOS_CARGANDO":
      return { ...estado, cargaCatalogos: "cargando", errorCatalogos: "" };
    case "CATALOGOS_LISTOS": {
      const { tipos, profesionales } = accion;
      return {
        ...estado,
        cargaCatalogos: "listo",
        tipos,
        profesionales,
        tipoSesionId: tipos.length === 1 ? String(tipos[0].id) : estado.tipoSesionId,
        profesionalId:
          profesionales.length === 1
            ? String(profesionales[0].id)
            : estado.profesionalId,
      };
    }
    case "CATALOGOS_ERROR":
      return { ...estado, cargaCatalogos: "error", errorCatalogos: accion.mensaje };
    case "REINTENTAR_CATALOGOS":
      return { ...estado, reintentoCatalogos: estado.reintentoCatalogos + 1 };
    case "CAMBIAR_TIPO":
      return {
        ...estado,
        tipoSesionId: accion.valor,
        horaSeleccionada: "",
        avisoReserva: "",
      };
    case "CAMBIAR_PROFESIONAL":
      return {
        ...estado,
        profesionalId: accion.valor,
        horaSeleccionada: "",
        avisoReserva: "",
      };
    case "IR_A_PASO":
      return { ...estado, paso: accion.paso, error: "", codigoError: "", errorHttp: 0 };
    case "CAMBIAR_FECHA":
      return {
        ...estado,
        fecha: accion.valor,
        horaSeleccionada: "",
        avisoReserva: "",
      };
    case "HUECOS_CARGANDO":
      return { ...estado, estadoHuecos: "cargando", huecos: [], errorHuecos: "" };
    case "HUECOS_LISTOS":
      return { ...estado, estadoHuecos: "listo", huecos: accion.huecos };
    case "HUECOS_ERROR":
      return {
        ...estado,
        estadoHuecos: "error",
        errorHuecos: accion.mensaje,
        horaSeleccionada: "",
      };
    case "REINTENTAR_HUECOS":
      return { ...estado, reintentoHuecos: estado.reintentoHuecos + 1 };
    case "SELECCIONAR_HORA":
      return { ...estado, horaSeleccionada: accion.valor, avisoReserva: "" };
    case "CAMBIAR_EMAIL":
      return {
        ...estado,
        email: accion.valor,
        codigo: "",
        tokenReserva: "",
        tokenObtenidoEn: 0,
        mensajeVerificacion: false,
      };
    case "CAMBIAR_CODIGO":
      return { ...estado, codigo: accion.valor };
    case "SOLICITUD_VERIFICACION":
      return {
        ...estado,
        mensajeVerificacion: true,
        segundosReenvio: 60,
        error: "",
        codigoError: "",
      };
    case "SEGUNDOS_REENVIO":
      return { ...estado, segundosReenvio: accion.valor };
    case "VERIFICACION_CONFIRMADA":
      return {
        ...estado,
        tokenReserva: accion.token,
        tokenObtenidoEn: accion.instanteObtencion,
        paso: 4,
        enviando: false,
        error: "",
      };
    case "CAMBIAR_NOMBRE":
      return { ...estado, nombre: accion.valor };
    case "CAMBIAR_TELEFONO":
      return { ...estado, telefono: accion.valor };
    case "RESERVA_ENVIANDO":
      return { ...estado, enviando: true, error: "", codigoError: "", errorHttp: 0 };
    case "RESERVA_ERROR":
      return {
        ...estado,
        enviando: false,
        error: accion.mensaje,
        codigoError: accion.codigo,
        errorHttp: accion.estadoHttp,
        paso:
          accion.codigo === "token_reserva_no_valido"
            ? 3
            : accion.codigo === "reserva_no_disponible"
              ? 2
              : estado.paso,
        tokenReserva:
          accion.codigo === "token_reserva_no_valido" ? "" : estado.tokenReserva,
        tokenObtenidoEn:
          accion.codigo === "token_reserva_no_valido" ? 0 : estado.tokenObtenidoEn,
        avisoReserva:
          accion.codigo === "reserva_no_disponible" ? accion.mensaje : estado.avisoReserva,
        horaSeleccionada:
          accion.codigo === "reserva_no_disponible" ? "" : estado.horaSeleccionada,
        reintentoHuecos:
          accion.codigo === "reserva_no_disponible"
            ? estado.reintentoHuecos + 1
            : estado.reintentoHuecos,
      };
    case "RESERVA_INDETERMINADA":
      return { ...estado, vista: "indeterminada", enviando: false };
    case "RESERVA_CONFIRMADA":
      return {
        ...estado,
        vista: "resultado",
        enviando: false,
        cita: accion.cita,
        codigoGestion: accion.codigoGestion,
      };
    case "COPIA_FALLIDA":
      return { ...estado, errorCopiado: true };
    case "REINICIAR":
      return crearEstadoInicial();
    default:
      return estado;
  }
}

function mensajeDeError(error) {
  if (error?.codigo === "reserva_no_disponible") {
    return "Ese hueco ya no está disponible. Actualiza la disponibilidad y elige otro.";
  }
  if (error?.codigo === "seguimiento_requiere_valoracion") {
    return "Para reservar un seguimiento, primero necesitas una valoración inicial.";
  }
  if (error?.codigo === "token_reserva_no_valido") {
    return "La verificación ha caducado. Vuelve a verificar tu email para continuar.";
  }
  if (error?.codigo === "servicio_no_disponible" || error?.estadoHttp === 503) {
    return "La reserva online no está disponible ahora";
  }
  if (error?.codigo === "limite_peticiones" || error?.estadoHttp === 429) {
    return "Has realizado demasiadas solicitudes. Espera un minuto e inténtalo de nuevo.";
  }
  return "No se pudo completar la petición. Inténtalo de nuevo más tarde.";
}

function obtenerCodigoApi(error) {
  return typeof error?.codigo === "string" ? error.codigo : "";
}

function PasoIndicador({ paso }) {
  const etiquetas = ["Sesión", "Fecha y hora", "Email", "Contacto"];
  return (
    <ol className={estilos.pasos} aria-label="Pasos de la reserva">
      {etiquetas.map((etiqueta, indice) => (
        <li key={etiqueta} aria-current={paso === indice + 1 ? "step" : undefined}>
          {indice + 1}. {etiqueta}
        </li>
      ))}
    </ol>
  );
}

function Reserva() {
  const [estado, dispatch] = useReducer(reductor, undefined, crearEstadoInicial);
  const envioEnCurso = useRef(false);
  const pasoAnterior = useRef(null);
  const fechaMaxima = sumarDias(fechaInicial, 60);

  useEffect(() => {
    const controlador = new AbortController();
    dispatch({ tipo: "CATALOGOS_CARGANDO" });
    Promise.all([
      obtenerTiposSesion({ signal: controlador.signal }),
      obtenerProfesionales({ signal: controlador.signal }),
    ])
      .then(([respuestaTipos, respuestaProfesionales]) => {
        if (
          !Array.isArray(respuestaTipos.tipos_sesion) ||
          !Array.isArray(respuestaProfesionales.profesionales)
        ) {
          throw new Error("Respuesta inválida");
        }
        dispatch({
          tipo: "CATALOGOS_LISTOS",
          tipos: respuestaTipos.tipos_sesion,
          profesionales: respuestaProfesionales.profesionales,
        });
      })
      .catch((error) => {
        if (error?.name !== "AbortError") {
          dispatch({ tipo: "CATALOGOS_ERROR", mensaje: mensajeDeError(error) });
        }
      });
    return () => controlador.abort();
  }, [estado.reintentoCatalogos]);

  useEffect(() => {
    if (
      estado.vista !== "flujo" ||
      estado.paso !== 2 ||
      !estado.tipoSesionId ||
      !estado.profesionalId ||
      !estado.fecha
    ) {
      return undefined;
    }
    const controlador = new AbortController();
    dispatch({ tipo: "HUECOS_CARGANDO" });
    obtenerHuecos({
      profesional_id: estado.profesionalId,
      tipo_sesion_id: estado.tipoSesionId,
      fecha: estado.fecha,
      signal: controlador.signal,
    })
      .then((respuesta) => {
        if (!Array.isArray(respuesta.huecos)) {
          throw new Error("Respuesta inválida");
        }
        dispatch({ tipo: "HUECOS_LISTOS", huecos: respuesta.huecos });
      })
      .catch((error) => {
        if (error?.name !== "AbortError") {
          dispatch({ tipo: "HUECOS_ERROR", mensaje: mensajeDeError(error) });
        }
      });
    return () => controlador.abort();
  }, [
    estado.fecha,
    estado.paso,
    estado.profesionalId,
    estado.reintentoHuecos,
    estado.tipoSesionId,
    estado.vista,
  ]);

  useEffect(() => {
    if (estado.segundosReenvio <= 0) {
      return undefined;
    }
    const temporizador = setTimeout(() => {
      dispatch({ tipo: "SEGUNDOS_REENVIO", valor: estado.segundosReenvio - 1 });
    }, 1000);
    return () => clearTimeout(temporizador);
  }, [estado.segundosReenvio]);

  useEffect(() => {
    const clavePaso = `${estado.vista}-${estado.paso}`;
    if (pasoAnterior.current !== null && pasoAnterior.current !== clavePaso) {
      document.getElementById("titulo-paso")?.focus();
    }
    pasoAnterior.current = clavePaso;
  }, [estado.paso, estado.vista]);

  async function enviarCodigo() {
    dispatch({ tipo: "SOLICITUD_VERIFICACION" });
    try {
      await solicitarVerificacion(estado.email.trim());
    } catch (error) {
      dispatch({
        tipo: "RESERVA_ERROR",
        mensaje: mensajeDeError(error),
        codigo: obtenerCodigoApi(error),
        estadoHttp: error?.estadoHttp ?? 0,
      });
    }
  }

  async function verificarEmail() {
    dispatch({ tipo: "RESERVA_ENVIANDO" });
    try {
      const respuesta = await confirmarVerificacion(
        estado.email.trim(),
        estado.codigo,
      );
      if (typeof respuesta.token_reserva !== "string" || !respuesta.token_reserva) {
        throw new Error("Respuesta inválida");
      }
      dispatch({
        tipo: "VERIFICACION_CONFIRMADA",
        token: respuesta.token_reserva,
        instanteObtencion: Date.now(),
      });
    } catch (error) {
      dispatch({
        tipo: "RESERVA_ERROR",
        mensaje: mensajeDeError(error),
        codigo: obtenerCodigoApi(error),
        estadoHttp: error?.estadoHttp ?? 0,
      });
    }
  }

  async function confirmarReserva() {
    if (envioEnCurso.current) {
      return;
    }
    if (Date.now() - estado.tokenObtenidoEn >= CADUCIDAD_TOKEN_MS) {
      dispatch({
        tipo: "RESERVA_ERROR",
        codigo: "token_reserva_no_valido",
        mensaje: mensajeDeError({ codigo: "token_reserva_no_valido" }),
      });
      return;
    }
    envioEnCurso.current = true;
    dispatch({ tipo: "RESERVA_ENVIANDO" });
    try {
      const respuesta = await reservarCita({
        token_reserva: estado.tokenReserva,
        nombre: estado.nombre.trim(),
        telefono: estado.telefono.trim(),
        tipo_sesion_id: Number(estado.tipoSesionId),
        profesional_id: Number(estado.profesionalId),
        inicio: estado.horaSeleccionada,
      });
      dispatch({
        tipo: "RESERVA_CONFIRMADA",
        cita: respuesta,
        codigoGestion: respuesta.codigo_gestion,
      });
    } catch (error) {
      if (error?.estado === "indeterminado") {
        dispatch({ tipo: "RESERVA_INDETERMINADA" });
      } else {
        dispatch({
          tipo: "RESERVA_ERROR",
          mensaje: mensajeDeError(error),
          codigo: obtenerCodigoApi(error),
          estadoHttp: error?.estadoHttp ?? 0,
        });
      }
    } finally {
      envioEnCurso.current = false;
    }
  }

  async function copiarCodigo() {
    try {
      await navigator.clipboard.writeText(estado.codigoGestion);
    } catch {
      dispatch({ tipo: "COPIA_FALLIDA" });
    }
  }

  function cambiarAValoracion() {
    const tipoValoracion = estado.tipos.find((tipo) =>
      tipo.nombre
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase()
        .includes("valoracion inicial"),
    );
    if (tipoValoracion) {
      dispatch({ tipo: "CAMBIAR_TIPO", valor: String(tipoValoracion.id) });
      dispatch({ tipo: "IR_A_PASO", paso: 2 });
    }
  }

  if (estado.vista === "indeterminada") {
    return <div className={estilos.asistente}><ReservaIndeterminada /></div>;
  }
  if (estado.vista === "resultado") {
    return (
      <div className={estilos.asistente}>
        <ResultadoReserva
          cita={{
            tipo: estado.cita.tipo,
            fechaHora: formatearCitaMadrid(estado.cita.fecha, estado.cita.hora),
          }}
          codigo={estado.codigoGestion}
          errorCopiado={estado.errorCopiado}
          alCopiar={copiarCodigo}
          alOtraReserva={() => {
            envioEnCurso.current = false;
            dispatch({ tipo: "REINICIAR" });
          }}
        />
      </div>
    );
  }

  return (
    <div className={estilos.asistente}>
      <PasoIndicador paso={estado.paso} />
      {estado.cargaCatalogos !== "listo" && (
        <h1 id="titulo-paso" tabIndex={-1}>Elige tu sesión</h1>
      )}
      {estado.cargaCatalogos === "cargando" && <p role="status">Cargando opciones de reserva…</p>}
      {estado.cargaCatalogos === "error" && (
        <div role="alert">
          <p>{estado.errorCatalogos}</p>
          <button type="button" onClick={() => dispatch({ tipo: "REINTENTAR_CATALOGOS" })}>Reintentar</button>
        </div>
      )}
      {estado.cargaCatalogos === "listo" && estado.paso === 1 && (
        <PasoTipoSesion
          tipos={estado.tipos}
          profesionales={estado.profesionales}
          tipoSesionId={estado.tipoSesionId}
          profesionalId={estado.profesionalId}
          alCambiarTipo={(valor) => dispatch({ tipo: "CAMBIAR_TIPO", valor })}
          alCambiarProfesional={(valor) => dispatch({ tipo: "CAMBIAR_PROFESIONAL", valor })}
          alContinuar={() => dispatch({ tipo: "IR_A_PASO", paso: 2 })}
          alReintentar={() => dispatch({ tipo: "REINTENTAR_CATALOGOS" })}
          error={estado.error}
        />
      )}
      {estado.paso === 2 && estado.cargaCatalogos === "listo" && (
        <PasoFechaHora
          fecha={estado.fecha}
          fechaMinima={fechaInicial}
          fechaMaxima={fechaMaxima}
          huecos={estado.huecos}
          horaSeleccionada={estado.horaSeleccionada}
          estadoHuecos={estado.estadoHuecos}
          error={estado.errorHuecos}
          aviso={estado.avisoReserva}
          alCambiarFecha={(valor) => dispatch({ tipo: "CAMBIAR_FECHA", valor })}
          alSeleccionarHora={(valor) => dispatch({ tipo: "SELECCIONAR_HORA", valor })}
          alReintentar={() => dispatch({ tipo: "REINTENTAR_HUECOS" })}
          alContinuar={() => dispatch({ tipo: "IR_A_PASO", paso: 3 })}
          alVolver={() => dispatch({ tipo: "IR_A_PASO", paso: 1 })}
          formatearHora={(inicio) => FORMATO_HORA_MADRID.format(new Date(inicio))}
        />
      )}
      {estado.paso === 3 && estado.cargaCatalogos === "listo" && (
        <PasoVerificacion
          email={estado.email}
          codigo={estado.codigo}
          mensaje={estado.mensajeVerificacion}
          error={estado.error}
          enviando={estado.enviando}
          segundosReenvio={estado.segundosReenvio}
          alCambiarEmail={(valor) => dispatch({ tipo: "CAMBIAR_EMAIL", valor })}
          alCambiarCodigo={(valor) => dispatch({ tipo: "CAMBIAR_CODIGO", valor })}
          alSolicitarCodigo={enviarCodigo}
          alConfirmar={verificarEmail}
          alVolver={() => dispatch({ tipo: "IR_A_PASO", paso: 2 })}
        />
      )}
      {estado.paso === 4 && estado.cargaCatalogos === "listo" && (
        <PasoContacto
          nombre={estado.nombre}
          telefono={estado.telefono}
          email={estado.email}
          resumen={{
            tipo: estado.tipos.find((tipo) => String(tipo.id) === estado.tipoSesionId)?.nombre,
            fechaHora: formatearCitaMadrid(
              estado.fecha,
              FORMATO_HORA_MADRID.format(new Date(estado.horaSeleccionada)),
            ),
            mostrarCambiarValoracion: estado.codigoError === "seguimiento_requiere_valoracion",
            mostrarReintentarHuecos: estado.codigoError === "reserva_no_disponible",
          }}
          error={estado.error}
          enviando={estado.enviando}
          alCambiarNombre={(valor) => dispatch({ tipo: "CAMBIAR_NOMBRE", valor })}
          alCambiarTelefono={(valor) => dispatch({ tipo: "CAMBIAR_TELEFONO", valor })}
          alConfirmar={confirmarReserva}
          alVolver={() => dispatch({ tipo: "IR_A_PASO", paso: 3 })}
          alCambiarValoracion={cambiarAValoracion}
        />
      )}
    </div>
  );
}

export default Reserva;