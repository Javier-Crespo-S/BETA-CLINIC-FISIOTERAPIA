const FORMATO_FECHA_HORA_MADRID = new Intl.DateTimeFormat("es-ES", {
  dateStyle: "long",
  timeStyle: "short",
  timeZone: "Europe/Madrid",
});
const PARTES_FECHA_HORA_MADRID = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  hour: "2-digit",
  hourCycle: "h23",
  minute: "2-digit",
  month: "2-digit",
  second: "2-digit",
  timeZone: "Europe/Madrid",
  year: "numeric",
});

export function formatearInicioMadrid(inicio) {
  return FORMATO_FECHA_HORA_MADRID.format(new Date(inicio));
}

export function formatearCitaMadrid(fecha, hora) {
  const [anio, mes, dia] = fecha.split("-").map(Number);
  const [horas, minutos] = hora.split(":").map(Number);
  const objetivo = Date.UTC(anio, mes - 1, dia, horas, minutos);
  let instante = objetivo;

  for (let intento = 0; intento < 2; intento += 1) {
    const partes = Object.fromEntries(
      PARTES_FECHA_HORA_MADRID.formatToParts(new Date(instante)).map(
        ({ type, value }) => [type, value],
      ),
    );
    const representado = Date.UTC(
      Number(partes.year),
      Number(partes.month) - 1,
      Number(partes.day),
      Number(partes.hour),
      Number(partes.minute),
      Number(partes.second),
    );
    const diferencia = objetivo - representado;

    if (diferencia === 0) {
      break;
    }
    instante += diferencia;
  }

  return FORMATO_FECHA_HORA_MADRID.format(new Date(instante));
}