import type { BookView, EditState } from "../../api/types";
import { Icon } from "../../shared/Icon";
import type { Theme } from "../../shared/theme/useTheme";

interface Props {
  ready: boolean;
  book: BookView | null;
  state: EditState;
  /** Con el editor abierto: hay algo que guardar, y deshacer es del texto. */
  isTyping: boolean;
  theme: Theme;
  onOpen: () => void;
  onSave: () => void;
  onUndo: () => void;
  onRedo: () => void;
  onToggleTheme: () => void;
}

export function Toolbar({ ready, book, state, isTyping, theme, ...on }: Props) {
  const themeName = theme === "dark" ? "Tema claro" : "Tema oscuro";
  const unsaved = state.unsaved || isTyping;
  return (
    // Un clic en un botón no le quita el teclado a la hoja.
    <header className="toolbar" onMouseDown={(event) => event.preventDefault()}>
      <button className="tool" disabled={!ready} onClick={on.onOpen}>
        <Icon name="open" />
        Abrir
      </button>
      <button
        className="tool"
        disabled={book === null || !unsaved}
        title="Guardar (Ctrl+S)"
        onClick={on.onSave}
      >
        <Icon name="save" />
        Guardar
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
