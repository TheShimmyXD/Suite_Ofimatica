import { message, open as askForFile } from "@tauri-apps/plugin-dialog";
import { useEffect, useEffectEvent } from "react";
import "./App.css";
import { FormulaBar } from "./features/workbook/FormulaBar";
import { FormatRibbon } from "./features/workbook/FormatRibbon";
import { SheetGrid } from "./features/workbook/SheetGrid";
import { StatusBar } from "./features/workbook/StatusBar";
import { Toolbar } from "./features/workbook/Toolbar";
import { useCellEditing } from "./features/workbook/useCellEditing";
import { useCloseGuard } from "./features/workbook/useCloseGuard";
import { useFormatting } from "./features/workbook/useFormatting";
import { useStructure } from "./features/workbook/useStructure";
import { useSummary } from "./features/workbook/useSummary";
import { useWorkbook } from "./features/workbook/useWorkbook";
import { useZoom } from "./features/workbook/useZoom";
import { useTheme } from "./shared/theme/useTheme";

const BOOK_FILES = [{ name: "Libros de Excel", extensions: ["xlsx", "xlsm"] }];
const LEAVING = { yes: "Guardar", no: "No guardar", cancel: "Cancelar" };

export default function App() {
  const [theme, toggleTheme] = useTheme();
  const workbook = useWorkbook();
  const { ready, book, sheet, styles, state, error } = workbook;
  const editing = useCellEditing(workbook);
  const formatting = useFormatting(workbook, editing);
  const structure = useStructure(workbook, editing);
  const summary = useSummary(workbook, editing);
  const [zoom, setZoom] = useZoom(workbook);

  /** Si se puede dejar el libro: no hay cambios, o el autor dijo qué hacer con ellos. */
  const mayLeave = async (): Promise<boolean> => {
    if (!(await editing.finish())) {
      return false;
    }
    if (!workbook.hasUnsaved()) {
      return true;
    }
    const answer = await message(`¿Guardar los cambios de «${book?.name}»?`, {
      title: "Suite Ofimática",
      kind: "warning",
      buttons: LEAVING,
    });
    // Cerrar la pregunta sin responder es cancelar.
    return answer === LEAVING.yes ? workbook.save() : answer === LEAVING.no;
  };
  useCloseGuard(mayLeave);

  const openFile = async () => {
    const path = await askForFile({ multiple: false, filters: BOOK_FILES });
    if (path !== null && (await mayLeave())) {
      await workbook.open(path);
    }
  };

  const onShortcut = useEffectEvent((event: KeyboardEvent) => {
    if (!event.ctrlKey || event.altKey) {
      return;
    }
    const key = event.key.toLowerCase();
    if (key === "s") {
      void editing.save();
    } else if (editing.draft !== null) {
      // Con el editor abierto, Ctrl+Z y Ctrl+Y son del texto.
      return;
    } else if (key === "y" || (key === "z" && event.shiftKey)) {
      void editing.redo();
    } else if (key === "z") {
      void editing.undo();
    } else if (event.shiftKey || !formatting.shortcut(key)) {
      return;
    }
    event.preventDefault();
  });
  useEffect(() => {
    const listen = (event: KeyboardEvent) => onShortcut(event);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);

  return (
    <div className="shell">
      <Toolbar
        ready={ready}
        book={book}
        state={state}
        isTyping={editing.draft !== null}
        theme={theme}
        onOpen={() => void openFile()}
        onSave={() => void editing.save()}
        onUndo={() => void editing.undo()}
        onRedo={() => void editing.redo()}
        onToggleTheme={toggleTheme}
      />
      {sheet && <FormatRibbon formatting={formatting} />}
      {sheet && <FormulaBar editing={editing} />}
      {error !== null && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {sheet && editing.ground ? (
        <SheetGrid
          key={sheet.key}
          layout={sheet.layout}
          ground={editing.ground}
          zoom={zoom}
          styles={styles}
          store={sheet.store}
          pictures={sheet.pictures}
          theme={theme}
          editing={editing}
          onZoom={setZoom}
          onLines={structure.changeLines}
        />
      ) : (
        <main className="empty">{ready ? "Abre un libro para empezar." : "Preparando…"}</main>
      )}
      <StatusBar
        tabs={book?.tabs ?? []}
        chosen={sheet?.index}
        onChoose={(index) => void editing.choose(index)}
        onAdd={structure.addSheet}
        onRemove={structure.removeSheet}
        summary={summary}
        zoom={zoom}
        onZoom={setZoom}
        onLeave={editing.focusSheet}
      />
      {structure.isBusy && <div className="veil" role="status" aria-label="Cambiando el libro…" />}
    </div>
  );
}
