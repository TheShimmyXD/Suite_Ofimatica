import { useEffect, useState } from "react";
import type { Backup } from "../../api/files";
import { momentText } from "../../shared/moment";

interface Props {
  readBackup: () => Promise<Backup | null>;
  onSaveAs: () => void;
  onSaveAsText: () => void;
  onRestore: () => void;
  close: () => void;
}

/** Lo que abre la flecha de Guardar. El respaldo se busca cada vez: guardar lo cambia. */
export function SaveMenu({ readBackup, onSaveAs, onSaveAsText, onRestore, close }: Props) {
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
      <button className="menu-item" title="Ctrl+Mayús+S o F12" onClick={run(onSaveAs)}>
        Guardar como...
      </button>
      <button
        className="menu-item"
        title="Los valores de la hoja a la vista, para otros programas."
        onClick={run(onSaveAsText)}
      >
        Guardar como CSV...
      </button>
      <button
        className="menu-item"
        disabled={backup === null}
        title={
          backup === null
            ? "El respaldo se crea al guardar por primera vez."
            : `Trae lo que hay en ${backup.name}. Nada se guarda hasta que guardes, y Ctrl+Z lo deshace.`
        }
        onClick={run(onRestore)}
      >
        Volver al respaldo
        {backup !== null && <small>{momentText(backup.when)}</small>}
      </button>
    </>
  );
}
