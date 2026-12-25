// Vite sirve la interfaz; Vitest corre las pruebas con la misma configuración.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    // Solo la máquina local, igual que la API. Es el puerto de entrypoints/api/run.py.
    host: "127.0.0.1",
    port: 5175,
    strictPort: true,
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    // Cada archivo va aislado: si no, uno puede usar lo que simuló otro. Con uno por núcleo, los
    // procesos ocupaban 2,6 GB; con seis, 1,8 GB, y tardan casi lo mismo.
    maxWorkers: 6,
    // Más que la espera de setup.ts: así falla ella, que dice qué faltó.
    testTimeout: 30_000,
  },
});
