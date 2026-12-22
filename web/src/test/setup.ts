// Comparadores de Testing Library y limpieza entre pruebas. La red no se usa nunca: un fetch
// sin simular falla.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

vi.stubGlobal(
  "fetch",
  vi.fn(() => Promise.reject(new Error("Las pruebas no usan la red: simula la API."))),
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
