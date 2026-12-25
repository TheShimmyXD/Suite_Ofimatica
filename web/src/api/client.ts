// El único lugar que habla con el Python.
import { cellName } from "../shared/references";
import type {
  ApiSession,
  Area,
  AutoSummed,
  BookView,
  CellEntry,
  CellView,
  CurrentBook,
  Edited,
  EditState,
  FillKind,
  FormatChange,
  FormatChoices,
  FormulaHelps,
  LineResize,
  Lines,
  MergeKind,
  PasteKind,
  Place,
  SheetAnnotations,
  SheetLayout,
  Spot,
  StyleView,
  SummaryView,
} from "./types";
import type { AlertView } from "./validation";

/** Un error de la API, ya en español para la pantalla. */
export class ApiError extends Error {}

/** La hoja está protegida y no lo deja: se dice en un aviso, como en Excel. */
export class ProtectedSheet extends ApiError {}

/** La validación de la celda no admite lo escrito: alert es lo que hay que preguntar. */
export class RefusedEntry extends ApiError {
  readonly alert: AlertView;

  constructor(alert: AlertView) {
    super(alert.text);
    this.alert = alert;
  }
}

const STATUS_MESSAGES: Record<number, string> = {
  401: "La API rechazó el token de esta sesión.",
  403: "La API rechazó el origen de la ventana.",
};

async function errorFor(response: Response): Promise<ApiError> {
  const known = STATUS_MESSAGES[response.status];
  if (known !== undefined) {
    return new ApiError(known);
  }
  try {
    const body = (await response.json()) as { detail?: unknown; alert?: AlertView };
    if (response.status === 409 && body.alert) {
      return new RefusedEntry(body.alert);
    }
    if (typeof body.detail === "string") {
      const Reason = response.status === 423 ? ProtectedSheet : ApiError;
      return new Reason(body.detail);
    }
  } catch {
    // Sin cuerpo JSON: queda el mensaje por código.
  }
  return new ApiError(`La API respondió con el código ${response.status}.`);
}

async function send(
  session: ApiSession,
  path: string,
  body?: unknown,
  base = "/workbook",
): Promise<Response> {
  if (session.port === null) {
    throw new ApiError(session.error ?? "La API de Python no está lista.");
  }
  const headers = new Headers({ Authorization: `Bearer ${session.token}` });
  const init: RequestInit = { headers };
  if (body !== undefined) {
    headers.set("Content-Type", "application/json");
    init.method = "POST";
    init.body = JSON.stringify(body);
  }
  const response = await fetch(`http://127.0.0.1:${session.port}/api${base}${path}`, init);
  if (!response.ok) {
    throw await errorFor(response);
  }
  return response;
}

/** Con body es un POST. base es la parte de la API; si no se dice, la del libro abierto. */
export async function request<T>(
  session: ApiSession,
  path: string,
  body?: unknown,
  base?: string,
): Promise<T> {
  return (await (await send(session, path, body, base)).json()) as T;
}

/** Lo mismo cuando la respuesta es un archivo. */
export async function requestBytes(
  session: ApiSession,
  path: string,
  body: unknown,
  base: string,
): Promise<Uint8Array> {
  return new Uint8Array(await (await send(session, path, body, base)).arrayBuffer());
}

export const rangeName = (area: Area) =>
  `${cellName(area.top, area.left)}:${cellName(area.bottom, area.right)}`;

/** De dónde sale lo que se pega. */
interface Source {
  sheet: number;
  area: Area;
}

type SentCell = Omit<CellView, "look"> & { look: number | null };

/** Lo que hace falta para pintar un libro. base es la parte de la API que lo tiene. */
export const readerOf = (base: string) => ({
  styles: async (session: ApiSession) =>
    (await request<{ styles: StyleView[] }>(session, "/styles", undefined, base)).styles,
  layout: (session: ApiSession, sheet: number) =>
    request<SheetLayout>(session, `/sheets/${sheet}`, undefined, base),
  image: async (session: ApiSession, part: string) =>
    (await send(session, `/images?part=${encodeURIComponent(part)}`, undefined, base)).blob(),
  cells: async (session: ApiSession, sheet: number, area: Area) => {
    const path = `/sheets/${sheet}/cells?area=${rangeName(area)}`;
    // Cada aspecto viaja una vez y las celdas dicen cuál es el suyo.
    const { cells, looks } = await request<{ cells: SentCell[]; looks: StyleView[] }>(
      session,
      path,
      undefined,
      base,
    );
    return cells.map((cell): CellView => ({
      ...cell,
      look: cell.look === null ? null : looks[cell.look],
    }));
  },
});

export type BookReader = ReturnType<typeof readerOf>;

export const workbookApi = {
  ...readerOf("/workbook"),
  current: (session: ApiSession) => request<CurrentBook>(session, ""),
  open: (session: ApiSession, path: string) => request<BookView>(session, "/open", { path }),
  /** Pone al día las fórmulas; devuelve en qué hojas cambió algo. */
  recalculate: async (session: ApiSession) =>
    (await request<{ sheets: number[] }>(session, "/recalculate", {})).sheets,
  formatChoices: (session: ApiSession) => request<FormatChoices>(session, "/format-choices"),

  /** Lo que muestra la barra de una celda, listo para editarlo. */
  entry: (session: ApiSession, sheet: number, row: number, column: number) =>
    request<CellEntry>(session, `/sheets/${sheet}/entry?cell=${cellName(row, column)}`),
  /** Lo que se ofrece al escribir una fórmula. */
  helps: (session: ApiSession) => request<FormulaHelps>(session, "/helps"),
  /** Lo que hace Alt+= con esa área elegida. */
  autoSum: (session: ApiSession, sheet: number, area: Area, active: Spot) =>
    request<AutoSummed>(session, `/sheets/${sheet}/sum`, {
      area: rangeName(area),
      cell: cellName(active.row, active.column),
    }),
  /** A dónde lleva Ctrl+flecha desde una celda. */
  edge: (session: ApiSession, sheet: number, from: Spot, down: number, right: number) => {
    const cell = cellName(from.row, from.column);
    const path = `/sheets/${sheet}/edge?cell=${cell}&down=${down}&right=${right}`;
    return request<Spot>(session, path);
  },
  /** Lo que dice la barra de estado del área, con el formato de la celda activa. */
  summary: (session: ApiSession, sheet: number, area: Area, active: Spot) => {
    const cell = cellName(active.row, active.column);
    const path = `/sheets/${sheet}/summary?area=${rangeName(area)}&cell=${cell}`;
    return request<SummaryView>(session, path);
  },
  /** A dónde lleva lo escrito en el cuadro de nombres, visto desde esa hoja. */
  find: (session: ApiSession, sheet: number, text: string) =>
    request<Place>(session, `/sheets/${sheet}/find?text=${encodeURIComponent(text)}`),
  /** RefusedEntry si la validación de la celda no lo admite, salvo que ya se haya aceptado. */
  edit: (
    session: ApiSession,
    sheet: number,
    row: number,
    column: number,
    text: string,
    accepted = false,
  ) => request<Edited>(session, `/sheets/${sheet}/edit`, { row, column, text, accepted }),
  clear: (session: ApiSession, sheet: number, area: Area) =>
    request<Edited>(session, `/sheets/${sheet}/clear`, { area: rangeName(area) }),
  format: (session: ApiSession, sheet: number, area: Area, change: FormatChange) =>
    request<Edited>(session, `/sheets/${sheet}/format`, { ...change, area: rangeName(area) }),
  /** El formato de la celda activa, con un decimal más o uno menos, en todo el rango. */
  decimals: (session: ApiSession, sheet: number, area: Area, active: Spot, step: 1 | -1) => {
    const cell = cellName(active.row, active.column);
    return request<Edited>(session, `/sheets/${sheet}/decimals`, {
      area: rangeName(area),
      cell,
      step,
    });
  },
  merge: (session: ApiSession, sheet: number, area: Area, kind: MergeKind) =>
    request<Edited>(session, `/sheets/${sheet}/merge`, { area: rangeName(area), kind }),
  /** El texto que se lleva a otros programas al copiar un área. */
  copiedText: async (session: ApiSession, sheet: number, area: Area) =>
    (await request<{ text: string }>(session, `/sheets/${sheet}/text?area=${rangeName(area)}`))
      .text,
  /** Pega en target lo copiado de una hoja del libro. turns es trasponer. */
  paste: (
    session: ApiSession,
    sheet: number,
    target: Area,
    from: Source,
    kind: PasteKind,
    turns: boolean,
  ) =>
    request<Edited>(session, `/sheets/${sheet}/paste`, {
      sheet: from.sheet,
      source: rangeName(from.area),
      area: rangeName(target),
      kind,
      turns,
    }),
  /** Lleva a esa hoja lo cortado de otra, o de la misma. */
  cut: (session: ApiSession, sheet: number, target: Area, from: Source) =>
    request<Edited>(session, `/sheets/${sheet}/cut`, {
      sheet: from.sheet,
      source: rangeName(from.area),
      area: rangeName(target),
    }),
  /** Escribe un texto de otro programa. */
  pasteText: (session: ApiSession, sheet: number, target: Area, text: string) =>
    request<Edited>(session, `/sheets/${sheet}/paste-text`, { area: rangeName(target), text }),
  /** Lo que deja arrastrar el controlador de source hasta target, que lo contiene. */
  fill: (session: ApiSession, sheet: number, source: Area, target: Area, kind: FillKind) =>
    request<Edited>(session, `/sheets/${sheet}/fill`, {
      source: rangeName(source),
      area: rangeName(target),
      kind,
    }),
  /** Doble clic en el controlador: hasta donde termina lo de alrededor. */
  fillBelow: (session: ApiSession, sheet: number, source: Area) =>
    request<Edited>(session, `/sheets/${sheet}/fill-below`, { source: rangeName(source) }),
  /** Borra de source lo que queda fuera de kept; todo, si es lo mismo. */
  shrink: (session: ApiSession, sheet: number, source: Area, kept: Area) =>
    request<Edited>(session, `/sheets/${sheet}/shrink`, {
      source: rangeName(source),
      area: rangeName(kept),
    }),
  /** Copiar formato: el de from, en todo lo elegido. */
  brush: (session: ApiSession, sheet: number, target: Area, from: Source) =>
    request<Edited>(session, `/sheets/${sheet}/paste`, {
      sheet: from.sheet,
      source: rangeName(from.area),
      area: rangeName(target),
      is_brush: true,
    }),
  /** Ctrl+D (isDown) o Ctrl+J. */
  repeat: (session: ApiSession, sheet: number, area: Area, isDown: boolean) =>
    request<Edited>(session, `/sheets/${sheet}/repeat`, {
      area: rangeName(area),
      is_down: isDown,
    }),
  /** Inserta antes de esas filas o columnas tantas como son, o las borra. */
  changeLines: (session: ApiSession, sheet: number, lines: Lines, deletes: boolean) =>
    request<Edited>(session, `/sheets/${sheet}/lines`, { ...lines, deletes }),
  /** El ancho, el alto o la visibilidad de unas filas o columnas enteras. */
  resizeLines: (session: ApiSession, sheet: number, change: LineResize) =>
    request<Edited>(session, `/sheets/${sheet}/sizes`, change),
  /** Lo que mide una columna en caracteres o una fila en puntos, como en el cuadro de Excel. */
  lineSize: async (session: ApiSession, sheet: number, line: number, of_rows: boolean) => {
    const path = `/sheets/${sheet}/sizes?line=${line}&of_rows=${of_rows}`;
    return (await request<{ size: number }>(session, path)).size;
  },
  /** Pone una hoja vacía antes de esa. */
  addSheet: (session: ApiSession, sheet: number) =>
    request<Edited>(session, `/sheets/${sheet}/add`, {}),
  removeSheet: (session: ApiSession, sheet: number) =>
    request<Edited>(session, `/sheets/${sheet}/remove`, {}),
  renameSheet: (session: ApiSession, sheet: number, name: string) =>
    request<Edited>(session, `/sheets/${sheet}/name`, { name }),
  /** Pone la hoja antes de esa otra; una más que la última es al final. */
  moveSheet: (session: ApiSession, sheet: number, before: number) =>
    request<Edited>(session, `/sheets/${sheet}/move`, { before }),
  copySheet: (session: ApiSession, sheet: number) =>
    request<Edited>(session, `/sheets/${sheet}/copy`, {}),
  showSheet: (session: ApiSession, sheet: number, visible: boolean) =>
    request<Edited>(session, `/sheets/${sheet}/visible`, { visible }),
  /** color en RRGGBB; null lo quita. */
  paintTab: (session: ApiSession, sheet: number, color: string | null) =>
    request<Edited>(session, `/sheets/${sheet}/tab-color`, { color }),
  annotations: (session: ApiSession, sheet: number) =>
    request<SheetAnnotations>(session, `/sheets/${sheet}/annotations`),
  writeNote: (session: ApiSession, sheet: number, { row, column }: Spot, text: string) =>
    request<Edited>(session, `/sheets/${sheet}/notes`, { cell: cellName(row, column), text }),
  removeNotes: (session: ApiSession, sheet: number, area: Area) =>
    request<Edited>(session, `/sheets/${sheet}/notes/remove`, { area: rangeName(area) }),
  /** address es la que se mostró: el Python no abre otra. */
  openLink: (session: ApiSession, sheet: number, { row, column }: Spot, address: string) =>
    request<object>(session, `/sheets/${sheet}/links/open`, {
      cell: cellName(row, column),
      address,
    }),
  undo: (session: ApiSession) => request<Edited>(session, "/undo", {}),
  redo: (session: ApiSession) => request<Edited>(session, "/redo", {}),
  /** sheet es la hoja a la vista: un CSV solo guarda esa. */
  save: (session: ApiSession, sheet: number) =>
    request<EditState>(session, `/save?sheet=${sheet}`, {}),
};
