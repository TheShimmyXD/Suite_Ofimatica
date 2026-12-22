// Monta la aplicación; nada más.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./shared/fonts/carlito.css";
import "./shared/theme/base.css";

const root = document.getElementById("root");
if (root === null) {
  throw new Error("Falta el elemento #root en index.html");
}
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
