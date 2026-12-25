import { useEffect, useState } from "react";
import type { Backup } from "../../api/files";
import { momentText } from "../../shared/moment";

interface Props {
  readBackup: () => Promise<Backup | null>;
  onSaveAs: () => void;
  onSaveAsText: () => void;
  onRestore: () => void;
  onCompareBackup: () => void;
  onCompareFile: () => void;
  close: () => void;
}

const NO_BACKUP = "El respaldo se crea al guardar por primera vez.";

/** Lo que abre la flecha de Guardar. El respaldo se busca cada vez: guardar lo cambia. */
export function SaveMenu({ readBackup, close, ...on }: Props) {
  const [backup, setBackup] = useState<Backup | null>(null);
  useEffect(() => {
    let left = false;
    void readBackup().then((found) => {
      if (!left) {
        setBackup(found);
      }
    });
    return () => {
      left = true;
    };
  }, [readBackup]);

  const run = (order: () => void) => () => {
    close();
    order();
  };
  return (
    <>
      <button className="menu-item" title="Ctrl+Mayús+S o F12" onClick={run(on.onSaveAs)}>
        Guardar como...
      </button>
      <button
        className="menu-item"
        title="Los valores de la hoja a la vista, para otros programas."
        onClick={run(on.onSaveAsText)}
      >
        Guardar como CSV...
      </button>
      <button
        className="menu-item"
        disabled={backup === null}
        title={
          backup === null
            ? NO_BACKUP
            : `Trae lo que hay en ${backup.name}. Nada se guarda hasta que guardes, y Ctrl+Z lo deshace.`
        }
        onClick={run(on.onRestore)}
      >
        Volver al respaldo
        {backup !== null && <small>{momentText(backup.when)}</small>}
      </button>
      <button
        className="menu-item"
        disabled={backup === null}
        title={backup === null ? NO_BACKUP : `Qué cambió desde ${backup.name}, celda por celda.`}
        onClick={run(on.onCompareBackup)}
      >
        Comparar con el respaldo
      </button>
      <button
        className="menu-item"
        title="Qué cambió entre otro archivo y este libro, celda por celda."
        onClick={run(on.onCompareFile)}
      >
        Comparar con otro archivo...
      </button>
    </>
  );
}
