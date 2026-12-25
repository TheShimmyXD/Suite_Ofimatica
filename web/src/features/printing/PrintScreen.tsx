import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import { PageFields } from "./PageFields";
import { PagePreview } from "./PagePreview";
import { wholeNumber } from "./pageChoices";
import "./printing.css";
import type { Printing, Scope } from "./usePrinting";

interface Props {
  printing: Printing;
  /** El error de la última orden. */
  error: string | null;
}

const MAX_COPIES = 999;
const amount = (count: number) => count.toLocaleString("es-MX");
const printerText = (name: string, is_ready: boolean) =>
  `${name.replaceAll("_", " ")}${is_ready ? "" : " (sin conexión)"}`;

/** Como la de Excel: a la izquierda qué se imprime y cómo; a la derecha, cada página. */
export function PrintScreen({ printing, error }: Props) {
  const { shown, printers, printer, isBusy, notice } = printing;
  const [copies, setCopies] = useState("1");
  const [typed, setTyped] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const first = useRef<HTMLButtonElement>(null);
  const onPreviewError = useCallback(
    (reason: unknown) =>
      setFailure(`No se pudo mostrar la página: ${reason instanceof Error ? reason.message : ""}`),
    [],
  );

  const go = (page: number) => {
    setTyped(null);
    if (shown !== null && page !== shown.page && page >= 1 && page <= shown.count) {
      printing.setPage(page);
    }
  };
  const onKey = useEffectEvent((event: KeyboardEvent) => {
    const step = { PageDown: 1, PageUp: -1 }[event.key];
    if (event.key === "Escape") {
      event.preventDefault();
      printing.close();
    } else if (step !== undefined && shown !== null) {
      event.preventDefault();
      go(shown.page + step);
    }
  });
  useEffect(() => {
    first.current?.focus();
    const listen = (event: KeyboardEvent) => onKey(event);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);
  if (shown === null) {
    return null;
  }
  const { count, page, settings, scope, raw } = shown;
  const amountOfCopies = wholeNumber(copies, 1, MAX_COPIES);
  const canPrint = !isBusy && count > 0 && amountOfCopies !== null && printer !== "";
  const why = error ?? failure;
  return (
    <main className="print-screen" aria-label="Imprimir" aria-busy={isBusy}>
      <section className="print-options">
        <header>
          <h1>Imprimir</h1>
          <button className="tool" title="Volver a la hoja (Esc)" onClick={printing.close}>
            Cerrar
          </button>
        </header>
        <div className="print-orders">
          <button
            ref={first}
            className="print-now"
            disabled={!canPrint}
            onClick={() => amountOfCopies !== null && void printing.print(amountOfCopies)}
          >
            Imprimir
          </button>
          <button disabled={isBusy || count === 0} onClick={() => void printing.exportPdf()}>
            Exportar a PDF...
          </button>
        </div>
        <label>
          Impresora
          <select
            value={printer}
            disabled={printers.length === 0}
            onChange={({ target }) => printing.setPrinter(target.value)}
          >
            {printers.length === 0 && <option value="">No hay impresoras</option>}
            {printers.map(({ name, is_ready }) => (
              <option key={name} value={name}>
                {printerText(name, is_ready)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Copias
          <input
            type="number"
            min={1}
            max={MAX_COPIES}
            value={copies}
            aria-invalid={amountOfCopies === null}
            onChange={({ target }) => setCopies(target.value)}
          />
        </label>
        <label>
          Qué se imprime
          <select value={scope} onChange={({ target }) => printing.setScope(target.value as Scope)}>
            <option value="sheet">La hoja a la vista</option>
            <option value="book">Todo el libro</option>
          </select>
        </label>
        <PageFields settings={settings} onChange={(next) => void printing.setSettings(next)} />
        {scope === "book" && (
          <p className="print-note">
            La orientación, el papel, los márgenes y la escala son de la hoja a la vista.
          </p>
        )}
      </section>
      <section className="print-pages" aria-label="Vista previa">
        {why !== null && (
          <p className="error" role="alert">
            {why}
          </p>
        )}
        {notice !== null && (
          <p className="notice print-notice" role="status">
            {notice}
          </p>
        )}
        {count > 0 ? (
          <PagePreview raw={raw} label={`Página ${page} de ${count}`} onError={onPreviewError} />
        ) : (
          <p className="print-empty">No hay nada que imprimir: la hoja está vacía.</p>
        )}
        <nav aria-label="Páginas">
          <button
            className="tool"
            aria-label="Página anterior"
            title="Página anterior (Re Pág)"
            disabled={page <= 1}
            onClick={() => go(page - 1)}
          >
            &#9664;
          </button>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              go(wholeNumber(typed ?? "", 1, count) ?? page);
            }}
          >
            Página
            <input
              type="text"
              inputMode="numeric"
              aria-label="Página que se ve"
              value={typed ?? (count === 0 ? "0" : String(page))}
              disabled={count === 0}
              onFocus={({ target }) => target.select()}
              onChange={({ target }) => setTyped(target.value)}
              onBlur={() => setTyped(null)}
            />
            de {amount(count)}
          </form>
          <button
            className="tool"
            aria-label="Página siguiente"
            title="Página siguiente (Av Pág)"
            disabled={page >= count}
            onClick={() => go(page + 1)}
          >
            &#9654;
          </button>
        </nav>
      </section>
    </main>
  );
}
