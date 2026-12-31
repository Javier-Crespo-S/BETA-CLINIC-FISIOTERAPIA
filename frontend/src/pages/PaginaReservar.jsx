import { useEffect } from "react";

function PaginaReservar() {
  useEffect(() => {
    document.title = "Reservar cita | BETA CLINIC";
  }, []);

  return <h1>Reservar una cita</h1>;
}

export default PaginaReservar;