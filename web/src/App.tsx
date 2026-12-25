import { message, open as askForFile } from "@tauri-apps/plugin-dialog";
import { useEffect, useEffectEvent } from "react";
import "./App.css";
import "./features/files/files.css";
import { RecoveryNotice } from "./features/files/RecoveryNotice";
import { StartScreen } from "./features/files/StartScreen";
import { TextBand } from "./features/files/TextBand";
import { TextFormatDialog } from "./features/files/TextFormatDialog";
import { useFiles } from "./features/files/useFiles";
import { useSaving } from "./features/files/useSaving";
import { useTextFormat } from "./features/files/useTextFormat";
import { useAnnotations } from "./features/annotations/useAnnotations";
import { useClipboard } from "./features/clipboard/useClipboard";
import { FindDialog } from "./features/finding/FindDialog";
import { tabOf } from "./features/finding/findTabs";
import { useFinding } from "./features/finding/useFinding";
import { ComparisonScreen } from "./features/comparing/ComparisonScreen";
import { useComparison } from "./features/comparing/useComparison";
import { PrintScreen } from "./features/printing/PrintScreen";
import { usePrinting } from "./features/printing/usePrinting";
import { SortQuestions } from "./features/lists/SortDialogs";
import { useLists } from "./features/lists/useLists";
import { AlertDialog } from "./features/validation/AlertDialog";
import { useAlert } from "./features/validation/useAlert";
import { useChoices } from "./features/validation/useChoices";
import { FormulaBar } from "./features/workbook/FormulaBar";
import { FormulaHelper } from "./features/workbook/FormulaHelper";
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

const BOOKS = ["xlsx", "xlsm"];
const TEXTS = ["csv", "txt", "tsv", "tab"];
const BOOK_FILES = [
  { name: "Libros y CSV", extensions: [...BOOKS, ...TEXTS] },
  { name: "Libros de Excel", extensions: BOOKS },
  { name: "CSV y texto", extensions: TEXTS },
];
const LEAVING = { yes: "Guardar", no: "No guardar", cancel: "Cancelar" };

export default function App() {
  const [theme, toggleTheme] = useTheme();
  const alerts = useAlert();
  const workbook = useWorkbook(alerts.warn);
  const { ready, book, sheet, styles, state, error } = workbook;
  const editing = useCellEditing(workbook, alerts);
  const choices = useChoices(workbook, editing);
  const formatting = useFormatting(workbook, editing);
  const structure = useStructure(workbook, editing);
  const clipboard = useClipboard(workbook, editing, structure.run);
  const lists = useLists(workbook, editing, structure.keep);
  const finding = useFinding(workbook, editing, structure.keep);
  const summary = useSummary(workbook, editing);
  const notes = useAnnotations(workbook, editing);
  const [zoom, setZoom] = useZoom(workbook);
  const saving = useSaving(workbook, editing);
  const comparison = useComparison(workbook);
  const printing = usePrinting(workbook, editing);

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
    return answer === LEAVING.yes ? saving.saveFinished() : answer === LEAVING.no;
  };
  const files = useFiles(workbook, mayLeave);
  const text = useTextFormat(workbook, saving, mayLeave);
  useCloseGuard(mayLeave, files.forgetChanges);

  const openPath = async (path: string) => {
    if (await mayLeave()) {
      await workbook.open(path);
    }
  };
  const openFile = async () => {
    const path = await askForFile({ multiple: false, filters: BOOK_FILES });
    if (path !== null) {
      await openPath(path);
    }
  };

  /** Compara el libro, con lo que se esté escribiendo, con el archivo elegido como el de antes. */
  const compareFile = async () => {
    const title = "Comparar con...";
    const path = await askForFile({ title, multiple: false, filters: BOOK_FILES });
    if (path !== null && (await editing.finish())) {
      await comparison.withFile(path);
    }
  };
  const compareBackup = async () => {
    if (await editing.finish()) {
      await comparison.withBackup();
    }
  };

  const onShortcut = useEffectEvent((event: KeyboardEvent) => {
    if (comparison.view !== null || printing.shown !== null) {
      // Un cambio en el libro dejaría viejo lo que está a la vista.
      return;
    }
    const key = event.key.toLowerCase();
    const finds = event.shiftKey || !sheet ? undefined : tabOf(key);
    if (key === "f12") {
      event.preventDefault();
      void saving.saveAs();
      return;
    }
    if (!event.ctrlKey || event.altKey) {
      return;
    }
    if (key === "s") {
      void (event.shiftKey ? saving.saveAs() : saving.save());
    } else if (key === "u" && !event.shiftKey) {
      void files.create();
    } else if (key === "o" && !event.shiftKey) {
      void openFile();
    } else if (key === "p" && !event.shiftKey) {
      void printing.open();
    } else if (editing.draft !== null) {
      // Con el editor abierto, Ctrl+Z y Ctrl+Y son del texto.
      return;
    } else if (key === "y" || (key === "z" && event.shiftKey)) {
      void editing.redo();
    } else if (key === "z") {
      void editing.undo();
    } else if (finds !== undefined) {
      void finding.open(finds);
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

  if (comparison.view !== null) {
    const name = book?.name ?? "";
    return (
      <div className="shell">
        <ComparisonScreen comparison={comparison} name={name} zoom={zoom} theme={theme} />
      </div>
    );
  }
  if (printing.shown !== null) {
    return (
      <div className="shell">
        <PrintScreen printing={printing} error={error} />
      </div>
    );
  }
  return (
    <div className="shell">
      <Toolbar
        ready={ready}
        book={book}
        state={state}
        canPrint={sheet !== null}
        isTyping={editing.draft !== null}
        theme={theme}
        files={files}
        onNew={() => void files.create()}
        onOpen={() => void openFile()}
        onOpenRecent={(path) => void openPath(path)}
        onRestore={structure.restoreBackup}
        onCompareBackup={() => void compareBackup()}
        onCompareFile={() => void compareFile()}
        onPrint={() => void printing.open()}
        onSave={() => void saving.save()}
        onSaveAs={() => void saving.saveAs()}
        onSaveAsText={text.askToSave}
        onUndo={() => void editing.undo()}
        onRedo={() => void editing.redo()}
        onToggleTheme={toggleTheme}
      />
      {sheet && (
        <FormatRibbon
          formatting={formatting}
          clipboard={clipboard}
          lists={lists}
          finding={finding}
        />
      )}
      {sheet && <FormulaBar editing={editing} />}
      {text.open && (
        <TextBand
          format={text.open}
          onReread={text.askToRead}
          onSaveAsBook={() => void saving.saveAsBook()}
        />
      )}
      <RecoveryNotice
        lost={files.lost}
        onRecover={(lost) => void files.recover(lost)}
        onDiscard={(lost) => void files.discard(lost)}
      />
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
          notes={notes}
          choices={choices}
          clipboard={clipboard}
          lists={lists}
          onZoom={setZoom}
          onLines={structure.changeLines}
          onResize={structure.resizeLines}
          onReadSize={structure.readLineSize}
        />
      ) : (
        <StartScreen
          ready={ready}
          recent={files.recent}
          onCreate={() => void files.create()}
          onChoose={(path) => void openPath(path)}
        />
      )}
      {sheet && <FormulaHelper editing={editing} />}
      <StatusBar
        tabs={book?.tabs ?? []}
        hidden={book?.hidden ?? []}
        theme={workbook.choices?.colors ?? []}
        chosen={sheet?.index}
        onChoose={(index) => void editing.choose(index)}
        orders={structure.orders}
        summary={summary}
        zoom={zoom}
        onZoom={setZoom}
        rulesNote={sheet?.layout.rules_note ?? null}
        onLeave={editing.focusSheet}
      />
      <SortQuestions lists={lists} />
      {sheet && finding.tab && <FindDialog finding={finding} tab={finding.tab} />}
      {text.dialog && <TextFormatDialog {...text.dialog} />}
      {alerts.asked && <AlertDialog alert={alerts.asked.alert} onAnswer={alerts.asked.answer} />}
      {structure.isBusy && <div className="veil" role="status" aria-label="Cambiando el libro…" />}
      {comparison.isBusy && <div className="veil" role="status" aria-label="Comparando" />}
      {printing.isBusy && (
        <div className="veil" role="status" aria-label="Preparando las páginas" />
      )}
    </div>
  );
}
