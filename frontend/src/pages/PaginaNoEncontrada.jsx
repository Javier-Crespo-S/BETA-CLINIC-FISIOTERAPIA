import { useEffect } from "react";

function PaginaNoEncontrada() {
  useEffect(() => {
    document.title = "Página no encontrada | BETA CLINIC";
  }, []);

  return <h1>Página no encontrada</h1>;
}

export default PaginaNoEncontrada;