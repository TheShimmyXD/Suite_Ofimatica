// Las celdas que ya llegaron de la API. Se piden por bloques, a medida que se ven.
import type { Area, CellView } from "../../api/types";

export const BLOCK_ROWS = 64;
export const BLOCK_COLUMNS = 16;

type Load = (area: Area) => Promise<CellView[]>;

/** Las celdas de una hoja. Si la hoja cambia, se empieza con un almacén nuevo. */
export class CellStore {
  private readonly cells = new Map<string, CellView>();
  private readonly asked = new Set<string>();
  private readonly listeners = new Set<() => void>();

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
    for (
      let row = blockOf(Math.max(area.top, 1), BLOCK_ROWS);
      row <= area.bottom;
      row += BLOCK_ROWS
    ) {
      const first = blockOf(Math.max(area.left, 1), BLOCK_COLUMNS);
      for (let column = first; column <= area.right; column += BLOCK_COLUMNS) {
        void this.loadBlock(row, column);
      }
    }
  }

  /** Devuelve con qué dejar de escuchar. */
  subscribe(listener: () => void): () => void {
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
    const bottom = top + BLOCK_ROWS - 1;
    const right = left + BLOCK_COLUMNS - 1;
    try {
      for (const cell of await this.load({ top, left, bottom, right })) {
        this.cells.set(`${cell.row},${cell.column}`, cell);
      }
    } catch (error) {
      // Se olvida para volver a pedirlo la próxima vez que se vea.
      this.asked.delete(key);
      this.onError(error);
      return;
    }
    this.listeners.forEach((listener) => listener());
  }
}

/** Primera fila o columna del bloque donde cae index. */
function blockOf(index: number, size: number): number {
  return index - ((index - 1) % size);
}
