import estilos from "./Reserva.module.css";

export function PasoTipoSesion({
  tipos,
  profesionales,
  tipoSesionId,
  profesionalId,
  alCambiarTipo,
  alCambiarProfesional,
  alContinuar,
  alReintentar,
  error,
}) {
  return (
    <section aria-labelledby="titulo-paso">
      <h1 id="titulo-paso" tabIndex={-1}>Elige tu sesión</h1>
      {error && (
        <div className={estilos.error} role="alert">
          <p>{error}</p>
          <button type="button" onClick={alReintentar}>Reintentar</button>
        </div>
      )}
      <fieldset className={estilos.grupo}>
        <legend>Tipo de sesión</legend>
        {tipos.map((tipo) => (
          <label className={estilos.opcion} key={tipo.id}>
            <input
              type="radio"
              name="tipo-sesion"
              value={tipo.id}
              checked={tipoSesionId === String(tipo.id)}
              onChange={() => alCambiarTipo(String(tipo.id))}
            />
            <span>{tipo.nombre} <small>{tipo.duracion_minutos} min</small></span>
          </label>
        ))}
      </fieldset>
      {profesionales.length > 1 ? (
        <fieldset className={estilos.grupo}>
          <legend>Profesional</legend>
          {profesionales.map((profesional) => (
            <label className={estilos.opcion} key={profesional.id}>
              <input
                type="radio"
                name="profesional"
                value={profesional.id}
                checked={profesionalId === String(profesional.id)}
                onChange={() => alCambiarProfesional(String(profesional.id))}
              />
              <span>{profesional.nombre}</span>
            </label>
          ))}
        </fieldset>
      ) : (
        <p>Profesional: {profesionales[0]?.nombre}</p>
      )}
      <button
        className={estilos.botonPrincipal}
        type="button"
        disabled={!tipoSesionId || !profesionalId}
        onClick={alContinuar}
      >
        Continuar
      </button>
    </section>
  );
}

export function PasoFechaHora({
  fecha,
  fechaMinima,
  fechaMaxima,
  huecos,
  horaSeleccionada,
  estadoHuecos,
  error,
  aviso,
  alCambiarFecha,
  alSeleccionarHora,
  alReintentar,
  alContinuar,
  alVolver,
  formatearHora,
}) {
  return (
    <section aria-labelledby="titulo-paso">
      <h1 id="titulo-paso" tabIndex={-1}>Elige fecha y hora</h1>
      {aviso && <p className={estilos.error} id="aviso-reserva" role="alert">{aviso}</p>}
      <label className={estilos.campo} htmlFor="fecha-cita">Fecha</label>
      <input
        id="fecha-cita"
        type="date"
        min={fechaMinima}
        max={fechaMaxima}
        value={fecha}
        aria-describedby={error ? "error-huecos" : aviso ? "aviso-reserva" : undefined}
        onChange={(evento) => alCambiarFecha(evento.target.value)}
      />
      {estadoHuecos === "cargando" && <p role="status">Buscando horas disponibles…</p>}
      {estadoHuecos === "error" && (
        <div className={estilos.error} role="alert">
          <p id="error-huecos">{error}</p>
          <button type="button" onClick={alReintentar}>Reintentar</button>
        </div>
      )}
      {estadoHuecos === "listo" && huecos.length === 0 && (
        <p role="status">No hay horas disponibles para esta fecha. Prueba otro día.</p>
      )}
      {estadoHuecos === "listo" && huecos.length > 0 && (
        <fieldset className={estilos.grupo} aria-describedby={aviso ? "aviso-reserva" : undefined}>
          <legend>Horas disponibles</legend>
          <div className={estilos.huecos}>
            {huecos.map((hueco) => (
              <label className={estilos.opcionHora} key={hueco.inicio}>
                <input
                  type="radio"
                  name="hora-cita"
                  value={hueco.inicio}
                  checked={horaSeleccionada === hueco.inicio}
                  onChange={() => alSeleccionarHora(hueco.inicio)}
                />
                <span>{formatearHora(hueco.inicio)}</span>
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <div className={estilos.acciones}>
        <button type="button" onClick={alVolver}>Atrás</button>
        <button
          className={estilos.botonPrincipal}
          type="button"
          disabled={!horaSeleccionada || estadoHuecos !== "listo"}
          onClick={alContinuar}
        >
          Continuar
        </button>
      </div>
    </section>
  );
}

export function PasoVerificacion({
  email,
  codigo,
  mensaje,
  error,
  enviando,
  segundosReenvio,
  alCambiarEmail,
  alCambiarCodigo,
  alSolicitarCodigo,
  alConfirmar,
  alVolver,
}) {
  return (
    <section aria-labelledby="titulo-paso">
      <h1 id="titulo-paso" tabIndex={-1}>Verifica tu email</h1>
      <p>Te enviaremos un código para continuar con la reserva.</p>
      <label className={estilos.campo} htmlFor="email-reserva">Email</label>
      <input
        id="email-reserva"
        type="email"
        autoComplete="email"
        required
        value={email}
        aria-describedby={error ? "error-verificacion" : undefined}
        onChange={(evento) => alCambiarEmail(evento.target.value)}
      />
      {error && <p className={estilos.error} id="error-verificacion" role="alert">{error}</p>}
      {mensaje && <p role="status">Si el email es válido, recibirás un código.</p>}
      <button type="button" disabled={enviando || segundosReenvio > 0} onClick={alSolicitarCodigo}>
        {segundosReenvio > 0 ? `Reenviar código (${segundosReenvio} s)` : "Enviar código"}
      </button>
      <label className={estilos.campo} htmlFor="codigo-verificacion">Código de 6 dígitos</label>
      <input
        id="codigo-verificacion"
        type="text"
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9]{6}"
        maxLength={6}
        value={codigo}
        aria-describedby={error ? "error-verificacion" : undefined}
        onChange={(evento) => alCambiarCodigo(evento.target.value.replace(/\D/g, "").slice(0, 6))}
      />
      <div className={estilos.acciones}>
        <button type="button" onClick={alVolver}>Atrás</button>
        <button className={estilos.botonPrincipal} type="button" disabled={enviando || codigo.length !== 6} onClick={alConfirmar}>
          {enviando ? "Verificando…" : "Verificar email"}
        </button>
      </div>
    </section>
  );
}

export function PasoContacto({
  nombre,
  telefono,
  email,
  resumen,
  error,
  enviando,
  alCambiarNombre,
  alCambiarTelefono,
  alConfirmar,
  alVolver,
  alCambiarValoracion,
}) {
  return (
    <section aria-labelledby="titulo-paso">
      <h1 id="titulo-paso" tabIndex={-1}>Tus datos de contacto</h1>
      <label className={estilos.campo} htmlFor="nombre-reserva">Nombre</label>
      <input id="nombre-reserva" type="text" autoComplete="name" maxLength={120} required value={nombre} aria-describedby={error ? "error-reserva" : undefined} onChange={(evento) => alCambiarNombre(evento.target.value)} />
      <label className={estilos.campo} htmlFor="telefono-reserva">Teléfono</label>
      <input id="telefono-reserva" type="tel" autoComplete="tel" maxLength={32} required value={telefono} aria-describedby={error ? "error-reserva" : undefined} onChange={(evento) => alCambiarTelefono(evento.target.value)} />
      <label className={estilos.campo} htmlFor="email-verificado">Email verificado</label>
      <input id="email-verificado" type="email" value={email} readOnly />
      <h2>Resumen</h2>
      <p>{resumen.tipo} · {resumen.fechaHora} · Presencial</p>
      {error && (
        <div className={estilos.error} id="error-reserva" role="alert">
          <p>{error}</p>
          {resumen.mostrarCambiarValoracion && (
            <button type="button" onClick={alCambiarValoracion}>Cambiar a valoración inicial</button>
          )}
          {resumen.mostrarReintentarHuecos && (
            <button type="button" onClick={alVolver}>Volver a elegir hora</button>
          )}
        </div>
      )}
      <div className={estilos.acciones}>
        <button type="button" disabled={enviando} onClick={alVolver}>Atrás</button>
        <button className={estilos.botonPrincipal} type="button" disabled={enviando || !nombre.trim() || !telefono.trim()} onClick={alConfirmar}>
          {enviando ? "Enviando…" : "Confirmar reserva"}
        </button>
      </div>
    </section>
  );
}

export function ResultadoReserva({ cita, codigo, errorCopiado, alCopiar, alOtraReserva }) {
  return (
    <section aria-labelledby="titulo-paso">
      <h1 id="titulo-paso" tabIndex={-1}>Reserva confirmada</h1>
      <p>{cita.tipo} · {cita.fechaHora} · Presencial</p>
      <p>Código de gestión:</p>
      <output className={estilos.codigo}>{codigo}</output>
      <button type="button" onClick={alCopiar}>Copiar código</button>
      {errorCopiado && <p role="status">No se pudo copiar. Selecciona el código manualmente.</p>}
      <p>También recibirás el código por email.</p>
      <button className={estilos.botonPrincipal} type="button" onClick={alOtraReserva}>Hacer otra reserva</button>
    </section>
  );
}

export function ReservaIndeterminada() {
  return (
    <section aria-labelledby="titulo-paso">
      <h1 id="titulo-paso" tabIndex={-1}>No se pudo confirmar la reserva</h1>
      <p>Revisa tu email antes de volver a intentarlo.</p>
    </section>
  );
}