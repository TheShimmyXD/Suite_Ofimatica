import type { SummaryView } from "../../api/types";
import { SheetTabs } from "./SheetTabs";
import { LEAST_ZOOM, MOST_ZOOM, SLIDER_LENGTH, sliderAt, steppedZoom, zoomAt } from "./zoom";

interface Props extends React.ComponentProps<typeof SheetTabs> {
  /** null si no hay hoja o todavía no se sabe. */
  summary: SummaryView | null;
  /** En porcentaje. */
  zoom: number;
  onZoom: (zoom: number) => void;
  /** El formato condicional que no se ve; null si se ve todo. */
  rulesNote: string | null;
}

/** Abajo de todo: las pestañas, lo que suma lo elegido y el zoom. */
export function StatusBar({ summary, zoom, onZoom, rulesNote, onLeave, ...tabs }: Props) {
  const isOpen = tabs.chosen !== undefined;
  // Un botón no le quita el teclado a la hoja.
  const keepFocus = (event: React.MouseEvent) => event.preventDefault();
  return (
    <footer className="status-bar">
      <SheetTabs {...tabs} onLeave={onLeave} />
      {rulesNote !== null && (
        <span className="rules-note" role="note" title={rulesNote}>
          Hay formato condicional que no se muestra
        </span>
      )}
      <output className="summary" aria-label="Resumen de lo elegido">
        {summary?.average != null && <span>Promedio: {summary.average}</span>}
        {summary?.count != null && <span>Recuento: {summary.count}</span>}
        {summary?.total != null && <span>Suma: {summary.total}</span>}
      </output>
      {isOpen && (
        <div className="zoom" role="group" aria-label="Zoom">
          <button
            aria-label="Alejar"
            title="Alejar"
            disabled={zoom <= LEAST_ZOOM}
            onMouseDown={keepFocus}
            onClick={() => onZoom(steppedZoom(zoom, -1))}
          >
            −
          </button>
          <input
            type="range"
            aria-label="Nivel de zoom"
            aria-valuetext={`${zoom} %`}
            min={0}
            max={SLIDER_LENGTH}
            value={sliderAt(zoom)}
            onChange={(event) => onZoom(zoomAt(Number(event.target.value)))}
            onPointerUp={onLeave}
          />
          <button
            aria-label="Acercar"
            title="Acercar"
            disabled={zoom >= MOST_ZOOM}
            onMouseDown={keepFocus}
            onClick={() => onZoom(steppedZoom(zoom, 1))}
          >
            +
          </button>
          <button
            className="percent"
            title="Volver al 100 %"
            onMouseDown={keepFocus}
            onClick={() => onZoom(100)}
          >
            {zoom} %
          </button>
        </div>
      )}
    </footer>
  );
}
