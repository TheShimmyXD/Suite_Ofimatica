import type { TextFormat } from "../../api/types";
import { describe } from "./textFormat";

interface Props {
  format: TextFormat;
  onReread: () => void;
  onSaveAsBook: () => void;
}

/** Con un CSV abierto: cómo se leyó y qué no se guarda en él. */
export function TextBand({ format, onReread, onSaveAsBook }: Props) {
  return (
    <section className="notice" aria-label="Archivo CSV">
      <div>
        <span>
          CSV {describe(format)}. Solo guarda los valores de la hoja a la vista: los formatos, las
          fórmulas y las demás hojas se pierden.
        </span>
        <button className="tool" onClick={onReread}>
          Leer de otra forma...
        </button>
        <button className="tool" onClick={onSaveAsBook}>
          Guardar como libro de Excel...
        </button>
      </div>
    </section>
  );
}
