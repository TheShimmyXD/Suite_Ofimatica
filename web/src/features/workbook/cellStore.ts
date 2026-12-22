// Las celdas que ya llegaron de la API. Se piden por bloques, a medida que se ven.
import type { Area, CellView } from "../../api/types";

export const BLOCK_ROWS = 64;
export const BLOCK_COLUMNS = 16;

type Load = (area: Area) => Promise<CellView[]>;
/** Recibe el bloque que llegó. */
type Listener = (block: Area) => void;

/** Las celdas de una hoja. Si la hoja cambia, se empieza con un almacén nuevo. */
export class CellStore {
  private readonly cells = new Map<string, CellView>();
  private readonly asked = new Set<string>();
  private readonly listeners = new Set<Listener>();

  constructor(
    private readonly load: Load,
    private readonly onError: (error: unknown) => void = () => {},
  ) {}

  get(row: number, column: number): CellView | undefined {
    return this.cells.get(`${row},${column}`);
  }

  /** Si un texto vecino puede extenderse sobre ella. La que no ha llegado cuenta como vacía. */
  isEmpty(row: number, column: number): boolean {
    const cell = this.get(row, column);
    return cell === undefined || cell.kind === "empty";
  }

  /** Pide los bloques del área que falten. Cuando llega uno, avisa para volver a pintar. */
  request(area: Area): void {
    for (const { top, left } of blocksOf(area)) {
      void this.loadBlock(top, left);
    }
  }

  /** Devuelve con qué dejar de escuchar. */
  subscribe(listener: Listener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  private async loadBlock(top: number, left: number): Promise<void> {
    const key = `${top},${left}`;
    if (this.asked.has(key)) {
      return;
    }
    this.asked.add(key);
    const block = { top, left, bottom: top + BLOCK_ROWS - 1, right: left + BLOCK_COLUMNS - 1 };
    try {
      for (const cell of await this.load(block)) {
        this.cells.set(`${cell.row},${cell.column}`, cell);
      }
    } catch (error) {
      // Se olvida para volver a pedirlo la próxima vez que se vea.
      this.asked.delete(key);
      this.onError(error);
      return;
    }
    this.listeners.forEach((listener) => listener(block));
  }
}

/** Dónde empieza cada bloque que toca el área. */
export function blocksOf(area: Area): Pick<Area, "top" | "left">[] {
  const blocks = [];
  const first = blockOf(Math.max(area.left, 1), BLOCK_COLUMNS);
  for (
    let top = blockOf(Math.max(area.top, 1), BLOCK_ROWS);
    top <= area.bottom;
    top += BLOCK_ROWS
  ) {
    for (let left = first; left <= area.right; left += BLOCK_COLUMNS) {
      blocks.push({ top, left });
    }
  }
  return blocks;
}

/** Primera fila o columna del bloque donde cae index. */
function blockOf(index: number, size: number): number {
  return index - ((index - 1) % size);
}
