import { documentDir, join } from "@tauri-apps/api/path";
import { save as askWhereToSave } from "@tauri-apps/plugin-dialog";
import { filesApi } from "../../api/files";
import type { BookView, TextFormat } from "../../api/types";
import type { CellEditing } from "../workbook/useCellEditing";
import type { Workbook } from "../workbook/useWorkbook";

type Kind = "same" | "book" | "text";

const TEXT_FILES = { name: "CSV", extensions: ["csv", "txt", "tsv"] };

/** Un libro no cambia de tipo al cambiar de nombre: solo se ofrece el suyo. */
function filterFor(name: string) {
  const extension = name.toLowerCase().endsWith(".xlsm") ? "xlsm" : "xlsx";
  return { name: "Libro de Excel", extensions: [extension] };
}

/** El mismo nombre, con la extensión del tipo en que se va a guardar. */
const renamed = (path: string, extension: string) =>
  `${path.replace(/\.[^./\\]*$/, "")}.${extension}`;

/** Un libro nuevo se propone en Documentos; sin esa carpeta, donde diga el diálogo. */
const inDocuments = (path: string): Promise<string> =>
  documentDir()
    .then((folder) => join(folder, path))
    .catch(() => path);

/** Con qué nombre se propone. Un CSV que sigue siéndolo conserva su extensión. */
const proposedName = ({ path }: BookView, kind: Kind, isText: boolean): string => {
  if (kind === "same" || (kind === "text" && isText)) {
    return path;
  }
  return renamed(path, kind === "text" ? "csv" : "xlsx");
};

/** Guardar y guardar como. Todas dicen si el libro quedó guardado. */
export function useSaving(workbook: Workbook, editing: CellEditing) {
  const { book, sheet, command, rename } = workbook;

  /** kind es en qué se guarda; same, en lo mismo que está abierto. */
  const askAndSave = async (
    kind: Kind = "same",
    format: TextFormat | null = null,
  ): Promise<boolean> => {
    if (book === null) {
      return false;
    }
    const isText = Boolean(book.text);
    const path = proposedName(book, kind, isText);
    const target = await askWhereToSave({
      defaultPath: book.is_new ? await inDocuments(path) : path,
      filters: [kind === "text" || (kind === "same" && isText) ? TEXT_FILES : filterFor(path)],
    });
    if (target === null) {
      return false;
    }
    const done = await command(async (api) => {
      rename(await filesApi.saveAs(api, target, sheet?.index ?? 0, format));
      return true;
    });
    return done ?? false;
  };
  const finishAndSave = async (kind: Kind, format: TextFormat | null = null) =>
    (await editing.finish()) && (await askAndSave(kind, format));
  const saveAs = () => finishAndSave("same");

  return {
    saveAs,
    /** Los valores de la hoja a la vista, en un CSV escrito así. */
    saveAsText: (format: TextFormat) => finishAndSave("text", format),
    /** Un CSV abierto, con todo lo que él no guarda. */
    saveAsBook: () => finishAndSave("book"),
    /** Un libro nuevo todavía no tiene archivo: la primera vez se pregunta dónde va. */
    save: () => (book?.is_new ? saveAs() : editing.save()),
    /** Lo mismo cuando ya se terminó lo que se escribía: terminarlo otra vez lo repetiría. */
    saveFinished: () => (book?.is_new ? askAndSave() : workbook.save()),
  };
}

export type Saving = ReturnType<typeof useSaving>;
