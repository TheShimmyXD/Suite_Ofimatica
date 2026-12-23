import type { LostBook } from "../../api/files";
import { momentText } from "../../shared/moment";

interface Props {
  lost: LostBook[];
  onRecover: (lost: LostBook) => void;
  onDiscard: (lost: LostBook) => void;
}

// Los demás van saliendo a medida que se decide sobre estos.
const MAX_SHOWN = 3;

/** Ofrece lo que quedó sin guardar cuando la suite se cerró de golpe. */
export function RecoveryNotice({ lost, onRecover, onDiscard }: Props) {
  if (lost.length === 0) {
    return null;
  }
  return (
    <section className="notice" aria-label="Cambios sin guardar">
      {lost.slice(0, MAX_SHOWN).map((item) => (
        <div key={item.key}>
          <span title={item.folder}>
            La suite se cerró con cambios sin guardar en <b>{item.name}</b> ({momentText(item.when)}
            ).
          </span>
          <button className="tool" onClick={() => onRecover(item)}>
            Recuperar
          </button>
          <button className="tool" onClick={() => onDiscard(item)}>
            Descartar
          </button>
        </div>
      ))}
    </section>
  );
}
