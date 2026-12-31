import { Link, Outlet } from "react-router";
import estilos from "./Disposicion.module.css";

function Disposicion() {
  return (
    <div className={estilos.disposicion}>
      <a className={estilos.saltar} href="#contenido-principal">
        Saltar al contenido
      </a>
      <header className={estilos.encabezado}>
        <Link className={estilos.marca} to="/reservar">
          BETA CLINIC
        </Link>
      </header>
      <main
        className={estilos.contenido}
        id="contenido-principal"
        tabIndex={-1}
      >
        <Outlet />
      </main>
      <footer className={estilos.pie}>BETA CLINIC</footer>
    </div>
  );
}

export default Disposicion;