import { documentDir, join } from "@tauri-apps/api/path";
import { save as askWhereToSave } from "@tauri-apps/plugin-dialog";
import { filesApi } from "../../api/files";
import type { BookView } from "../../api/types";
import type { CellEditing } from "../workbook/useCellEditing";
import type { Workbook } from "../workbook/useWorkbook";

/** Un libro no cambia de tipo al cambiar de nombre: solo se ofrece el suyo. */
function filterFor(name: string) {
  const extension = name.toLowerCase().endsWith(".xlsm") ? "xlsm" : "xlsx";
  return [{ name: "Libro de Excel", extensions: [extension] }];
}

/** Un libro nuevo se propone en Documentos; sin esa carpeta, donde diga el diálogo. */
const proposed = async ({ is_new, path }: BookView): Promise<string> =>
  is_new
    ? documentDir()
        .then((folder) => join(folder, path))
        .catch(() => path)
    : path;

/** Guardar y guardar como. Todas dicen si el libro quedó guardado. */
export function useSaving(workbook: Workbook, editing: CellEditing) {
  const { book, command, rename } = workbook;

  const askAndSave = async (): Promise<boolean> => {
    if (book === null) {
      return false;
    }
    const target = await askWhereToSave({
      defaultPath: await proposed(book),
      filters: filterFor(book.path),
    });
    if (target === null) {
      return false;
    }
    const done = await command(async (api) => {
      rename(await filesApi.saveAs(api, target));
      return true;
    });
    return done ?? false;
  };
  const saveAs = async () => (await editing.finish()) && (await askAndSave());

  return {
    saveAs,
    /** Un libro nuevo todavía no tiene archivo: la primera vez se pregunta dónde va. */
    save: () => (book?.is_new ? saveAs() : editing.save()),
    /** Lo mismo cuando ya se terminó lo que se escribía: terminarlo otra vez lo repetiría. */
    saveFinished: () => (book?.is_new ? askAndSave() : workbook.save()),
  };
}
