import { getCurrentWindow } from "@tauri-apps/api/window";
import { useEffect, useEffectEvent } from "react";
import { runsInDesktop } from "../../api/session";

/**
 * Pregunta antes de cerrar la ventana. mayLeave devuelve false para dejarla abierta; onLeave es
 * lo último que se hace antes de cerrarla.
 */
export function useCloseGuard(
  mayLeave: () => Promise<boolean>,
  onLeave: () => Promise<unknown>,
): void {
  const ask = useEffectEvent(async () => {
    const leaves = await mayLeave();
    if (leaves) {
      await onLeave();
    }
    return leaves;
  });
  useEffect(() => {
    if (!runsInDesktop()) {
      return;
    }
    let asking = false;
    const listening = getCurrentWindow().onCloseRequested(async (event) => {
      // Con la pregunta a la vista, otro clic en cerrar no abre una segunda.
      if (asking) {
        event.preventDefault();
        return;
      }
      asking = true;
      try {
        if (!(await ask())) {
          event.preventDefault();
        }
      } finally {
        asking = false;
      }
    });
    return () => {
      void listening.then((stop) => stop());
    };
  }, []);
}
