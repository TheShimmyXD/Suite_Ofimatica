import { useEffect, useEffectEvent } from "react";
import type { Theme } from "../../shared/theme/useTheme";
import { ChangeList } from "./ChangeList";
import { KIND_ORDER, KINDS, sheetChangeText } from "./changes";
import "./comparing.css";
import { SidePair } from "./SidePair";
import type { ComparisonState } from "./useComparison";

interface Props {
  comparison: ComparisonState;
  /** El libro abierto, que es la versión de ahora. */
  name: string;
  zoom: number;
  theme: Theme;
}

const NOT_COMPARED =
  "No se comparan anchos, altos, notas, dibujos, gráficos, validaciones, formato condicional ni nombres. " +
  "El formato condicional con fórmulas no se pinta en la versión de antes.";
const amount = (count: number) => count.toLocaleString("es-MX");

/** Como Spreadsheet Compare: las dos versiones lado a lado y, debajo, la lista de cambios. */
export function ComparisonScreen({ comparison, name, zoom, theme }: Props) {
  const { view, shown, kinds, changes, chosen, error } = comparison;
  const leave = useEffectEvent((event: KeyboardEvent) => {
    if (event.key === "Escape") {
      event.preventDefault();
      comparison.close();
    }
  });
  useEffect(() => {
    const listen = (event: KeyboardEvent) => leave(event);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);
  if (view === null) {
    return null;
  }
  const { book, pairs, counts, sheet_changes: sheets } = view;
  const total = Object.values(counts).reduce((sum, count) => sum + count, 0);
  const listed = total - (counts.sheets ?? 0);
  return (
    <main className="comparison" aria-label="Comparación">
      <div className="side-names">
        <span title={book.path}>
          <b>Antes</b> {book.name}
        </span>
        <span>
          <b>Ahora</b> {name}
        </span>
        <button className="tool" title="Cerrar la comparación (Esc)" onClick={comparison.close}>
          Cerrar
        </button>
      </div>
      {error !== null && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {shown && (
        <SidePair
          key={shown.pair}
          shown={shown}
          pair={pairs[shown.pair]}
          changes={changes}
          chosen={chosen}
          names={{ old: `Antes, ${book.name}`, new: `Ahora, ${name}` }}
          zoom={zoom}
          theme={theme}
          onChoose={comparison.choose}
        />
      )}
      <div className="compared-sheets" role="tablist" aria-label="Hojas">
        {pairs.map((pair, place) => (
          <button
            key={pair.new}
            role="tab"
            aria-selected={place === shown?.pair}
            onClick={() => comparison.showPair(place)}
          >
            {pair.name}
            {pair.differences.length > 0 && <small>{amount(pair.differences.length)}</small>}
          </button>
        ))}
      </div>
      <section className="found">
        <div className="kinds">
          <strong>
            {total === 0
              ? "Las dos versiones son iguales"
              : total === 1
                ? "1 cambio"
                : `${amount(total)} cambios`}
          </strong>
          {KIND_ORDER.filter((kind) => counts[kind]).map((kind) => (
            <button
              key={kind}
              className="kind"
              aria-pressed={kinds.has(kind)}
              title={kinds.has(kind) ? "Ocultar estos cambios" : "Mostrar estos cambios"}
              onClick={() => comparison.toggleKind(kind)}
            >
              <i className="swatch" style={{ background: KINDS[kind].color }} />
              {KINDS[kind].name} <small>{amount(counts[kind] ?? 0)}</small>
            </button>
          ))}
          <span className="not-compared">{NOT_COMPARED}</span>
        </div>
        {view.shown < listed && (
          <p className="notice">
            Se listan los primeros {amount(view.shown)} de {amount(listed)} cambios.
          </p>
        )}
        {sheets.length > 0 && (
          <ul className="sheet-changes">
            {sheets.map((change) => (
              <li key={`${change.kind}${change.old},${change.new}`}>{sheetChangeText(change)}</li>
            ))}
          </ul>
        )}
        {listed > 0 && (
          <ChangeList
            changes={changes}
            pairs={pairs}
            chosen={chosen}
            onChoose={comparison.choose}
          />
        )}
      </section>
    </main>
  );
}
