import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";

function PaginaCita() {
  const [codigoRecibido] = useState(() => window.location.hash.slice(1));
  const fragmentoEliminado = useRef(false);
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    document.title = "Gestionar cita | BETA CLINIC";
  }, []);

  useEffect(() => {
    if (!codigoRecibido || fragmentoEliminado.current) {
      return;
    }

    fragmentoEliminado.current = true;
    navigate(
      {
        pathname: location.pathname,
        search: location.search,
        hash: "",
      },
      { replace: true },
    );
  }, [codigoRecibido, location.pathname, location.search, navigate]);

  return (
    <>
      <h1>Gestionar cita</h1>
      {codigoRecibido && <p role="status">Código recibido</p>}
    </>
  );
}

export default PaginaCita;