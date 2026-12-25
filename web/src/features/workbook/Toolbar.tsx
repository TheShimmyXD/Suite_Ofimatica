import type { BookView, EditState } from "../../api/types";
import { Icon } from "../../shared/Icon";
import { Menu } from "../../shared/Menu";
import type { Theme } from "../../shared/theme/useTheme";
import { RecentList } from "../files/RecentList";
import { SaveMenu } from "../files/SaveMenu";
import type { Files } from "../files/useFiles";

interface Props {
  ready: boolean;
  book: BookView | null;
  state: EditState;
  /** Si hay una hoja a la vista. */
  canPrint: boolean;
  /** Con el editor abierto: hay algo que guardar, y deshacer es del texto. */
  isTyping: boolean;
  theme: Theme;
  files: Files;
  onNew: () => void;
  onOpen: () => void;
  onOpenRecent: (path: string) => void;
  onRestore: () => void;
  onSave: () => void;
  onSaveAs: () => void;
  onSaveAsText: () => void;
  onCompareBackup: () => void;
  onCompareFile: () => void;
  onPrint: () => void;
  onUndo: () => void;
  onRedo: () => void;
  onToggleTheme: () => void;
}

export function Toolbar(props: Props) {
  const { ready, book, state, canPrint, isTyping, theme, files, ...on } = props;
  const themeName = theme === "dark" ? "Tema claro" : "Tema oscuro";
  const unsaved = state.unsaved || isTyping;
  return (
    // Un clic en un botón no le quita el teclado a la hoja.
    <header className="toolbar" onMouseDown={(event) => event.preventDefault()}>
      <button className="tool" disabled={!ready} title="Nuevo (Ctrl+U)" onClick={on.onNew}>
        <Icon name="new" />
        Nuevo
      </button>
      <span className="split">
        <button className="tool" disabled={!ready} title="Abrir (Ctrl+O)" onClick={on.onOpen}>
          <Icon name="open" />
          Abrir
        </button>
        <Menu
          name="Libros recientes"
          className="chevron"
          disabled={files.recent.length === 0}
          face={<Icon name="chevron" />}
        >
          {(close) => (
            <RecentList
              recent={files.recent}
              onChoose={(path) => {
                close();
                on.onOpenRecent(path);
              }}
            />
          )}
        </Menu>
      </span>
      <span className="split">
        <button
          className="tool"
          disabled={book === null || !(unsaved || book.is_new)}
          title="Guardar (Ctrl+S)"
          onClick={on.onSave}
        >
          <Icon name="save" />
          Guardar
        </button>
        <Menu
          name="Más formas de guardar"
          className="chevron"
          disabled={book === null}
          face={<Icon name="chevron" />}
        >
          {(close) => (
            <SaveMenu
              readBackup={files.readBackup}
              onSaveAs={on.onSaveAs}
              onSaveAsText={on.onSaveAsText}
              onRestore={on.onRestore}
              onCompareBackup={on.onCompareBackup}
              onCompareFile={on.onCompareFile}
              close={close}
            />
          )}
        </Menu>
      </span>
      <button className="tool" disabled={!canPrint} title="Imprimir (Ctrl+P)" onClick={on.onPrint}>
        <Icon name="print" />
        Imprimir
      </button>
      <span className="separator" />
      <button
        className="tool"
        disabled={isTyping || !state.can_undo}
        title="Deshacer (Ctrl+Z)"
        aria-label="Deshacer"
        onClick={on.onUndo}
      >
        <Icon name="undo" />
      </button>
      <button
        className="tool"
        disabled={isTyping || !state.can_redo}
        title="Rehacer (Ctrl+Y)"
        aria-label="Rehacer"
        onClick={on.onRedo}
      >
        <Icon name="redo" />
      </button>
      <span className="file" title={book?.path}>
        {book?.name}
      </span>
      {book !== null && unsaved && <span className="unsaved">Sin guardar</span>}
      <button className="tool" title={themeName} aria-label={themeName} onClick={on.onToggleTheme}>
        <Icon name={theme === "dark" ? "sun" : "moon"} />
      </button>
    </header>
  );
}
