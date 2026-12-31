import { useEffect } from "react";
import Reserva from "../features/reserva/Reserva.jsx";

function PaginaReservar() {
  useEffect(() => {
    document.title = "Reservar cita | BETA CLINIC";
  }, []);

  return <Reserva />;
}

export default PaginaReservar;