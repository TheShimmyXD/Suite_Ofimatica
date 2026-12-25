// Comparadores de Testing Library y limpieza entre pruebas. La red no se usa nunca: un fetch
// sin simular falla.
import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// Con el equipo cargado, abrir el libro simulado pasa del segundo que se espera por defecto.
configure({ asyncUtilTimeout: 10_000 });

vi.stubGlobal(
  "fetch",
  vi.fn((url: string, init?: RequestInit) =>
    // La ventana pide sola los archivos recientes al abrirse. Si eso fallara, su aviso saldría
    // antes o después que el de la prueba, según la carga del equipo.
    url.endsWith("/api/files") && init?.method !== "POST"
      ? Promise.resolve(Response.json({ recent: [], lost: [] }))
      : Promise.reject(new Error("Las pruebas no usan la red: simula la API.")),
  ),
);

// jsdom no los trae. La cuadrícula se mira en la ventana, no aquí.
class NoResizeObserver {
  observe() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", NoResizeObserver);
HTMLCanvasElement.prototype.getContext = () => null;

afterEach(() => {
  cleanup();
  localStorage.clear();
});
