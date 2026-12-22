import { open as askForFile } from "@tauri-apps/plugin-dialog";
import "./App.css";
import { SheetGrid } from "./features/workbook/SheetGrid";
import { useWorkbook } from "./features/workbook/useWorkbook";
import { Icon } from "./shared/Icon";
import { useTheme } from "./shared/theme/useTheme";

const BOOK_FILES = [{ name: "Libros de Excel", extensions: ["xlsx", "xlsm"] }];

export default function App() {
  const [theme, toggleTheme] = useTheme();
  const { ready, book, sheet, styles, store, error, open, choose } = useWorkbook();

  const openFile = async () => {
    const path = await askForFile({ multiple: false, filters: BOOK_FILES });
    if (path !== null) {
      await open(path);
    }
  };
  const themeName = theme === "dark" ? "Tema claro" : "Tema oscuro";

  return (
    <div className="shell">
      <header className="toolbar">
        <button className="tool" disabled={!ready} onClick={() => void openFile()}>
          <Icon name="open" />
          Abrir
        </button>
        <span className="file" title={book?.path}>
          {book?.name}
        </span>
        <button className="tool" title={themeName} aria-label={themeName} onClick={toggleTheme}>
          <Icon name={theme === "dark" ? "sun" : "moon"} />
        </button>
      </header>
      {error !== null && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {sheet && store ? (
        <SheetGrid
          key={sheet.index}
          layout={sheet.layout}
          styles={styles}
          store={store}
          theme={theme}
        />
      ) : (
        <main className="empty">{ready ? "Abre un libro para empezar." : "Preparando…"}</main>
      )}
      <footer className="tabs" role="tablist" aria-label="Hojas">
        {book?.tabs.map((tab) => (
          <button
            key={tab.index}
            role="tab"
            aria-selected={tab.index === sheet?.index}
            disabled={!tab.has_cells}
            title={tab.has_cells ? undefined : "Las hojas de gráfico todavía no se muestran"}
            onClick={() => void choose(tab.index)}
          >
            {tab.name}
          </button>
        ))}
      </footer>
    </div>
  );
}
