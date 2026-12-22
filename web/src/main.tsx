// Monta la aplicación, y el banco de fluidez si bench/scroll_window.py dejó su marca.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./shared/fonts/carlito.css";
import "./shared/theme/base.css";

const root = document.getElementById("root");
if (root === null) {
  throw new Error("Falta el elemento #root en index.html");
}
if (localStorage.getItem("scroll-bench") !== null) {
  void import("./features/workbook/scrollBench").then((bench) => bench.runScrollBench());
}
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
