import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import Disposicion from "./layout/Disposicion.jsx";
import PaginaCita from "./pages/PaginaCita.jsx";
import PaginaNoEncontrada from "./pages/PaginaNoEncontrada.jsx";
import PaginaReservar from "./pages/PaginaReservar.jsx";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Disposicion />}>
          <Route path="/" element={<Navigate to="/reservar" replace />} />
          <Route path="/reservar" element={<PaginaReservar />} />
          <Route path="/cita" element={<PaginaCita />} />
          <Route path="*" element={<PaginaNoEncontrada />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
