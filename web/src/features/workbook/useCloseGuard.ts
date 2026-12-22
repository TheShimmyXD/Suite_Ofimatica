import { getCurrentWindow } from "@tauri-apps/api/window";
import { useEffect, useEffectEvent } from "react";
import { runsInDesktop } from "../../api/session";

/** Pregunta antes de cerrar la ventana. mayLeave devuelve false para dejarla abierta. */
export function useCloseGuard(mayLeave: () => Promise<boolean>): void {
  const ask = useEffectEvent(mayLeave);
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
