import { useEffect, useRef, type PointerEvent, type RefObject } from "react";
import type { Area } from "../../api/types";
import type { Theme } from "../../shared/theme/useTheme";
import { HEAD_HEIGHT, HEAD_WIDTH, hitAt, type View } from "../workbook/panes";
import { areaAt } from "../workbook/selection";
import { useSheetPainter } from "../workbook/useSheetPainter";
import { paintChanges, type Tint } from "./paintChanges";
import type { SideAxes, SideSheet } from "./useComparison";

interface Props {
  box: RefObject<HTMLDivElement | null>;
  sheet: SideSheet;
  axes: SideAxes;
  scale: number;
  theme: Theme;
  tints: Tint[];
  /** Lo que se eligió en la lista; null si en esta versión no está. */
  chosen: Area | null;
  name: string;
  onScroll: () => void;
  onPick: (row: number, column: number) => void;
}

const A1: Area = { top: 1, left: 1, bottom: 1, right: 1 };
const NO_NOTES: never[] = [];

/** Una hoja que solo se mira, con los colores de lo que cambió. */
export function SideGrid({ box, sheet, axes, scale, theme, tints, chosen, ...rest }: Props) {
  const { name, onScroll, onPick } = rest;
  const paper = useRef<HTMLCanvasElement>(null);
  const marks = useRef<HTMLCanvasElement>(null);
  const changes = useRef<HTMLCanvasElement>(null);
  const noEditor = useRef<HTMLTextAreaElement>(null);
  const { rows, columns, styles, layout } = axes;

  // Una fila entera llega más allá de lo que ofrece la hoja.
  const range = chosen && {
    ...chosen,
    bottom: Math.min(chosen.bottom, rows.count),
    right: Math.min(chosen.right, columns.count),
  };
  useSheetPainter(
    { box, paper, marks, editor: noEditor },
    {
      ...{ rows, columns, layout, styles, theme, scale },
      ...{ store: sheet.store, pictures: sheet.pictures, noted: NO_NOTES },
    },
    {
      ...{ range: range ?? A1, active: range ?? A1, text: null, hasHandle: false },
      ...{ referred: null, copied: null, pulled: null, cleared: null },
    },
  );

  const viewOf = (scroller: HTMLDivElement): View => ({
    ...{ rows, columns, layout },
    ...{ scrollTop: Math.round(scroller.scrollTop), scrollLeft: Math.round(scroller.scrollLeft) },
    ...{ width: scroller.clientWidth, height: scroller.clientHeight },
  });

  useEffect(() => {
    const [scroller, canvas] = [box.current, changes.current];
    if (scroller === null || canvas === null) {
      return;
    }
    let pending = 0;
    const draw = () => {
      pending = 0;
      const { scrollTop, scrollLeft, clientWidth: width, clientHeight: height } = scroller;
      const at = { scrollTop: Math.round(scrollTop), scrollLeft: Math.round(scrollLeft) };
      paintChanges(canvas, { rows, columns, layout, ...at, width, height }, tints);
    };
    const schedule = () => {
      pending ||= requestAnimationFrame(draw);
    };
    const observer = new ResizeObserver(schedule);
    observer.observe(scroller);
    scroller.addEventListener("scroll", schedule, { passive: true });
    schedule();
    return () => {
      cancelAnimationFrame(pending);
      observer.disconnect();
      scroller.removeEventListener("scroll", schedule);
    };
  }, [box, rows, columns, layout, tints]);

  const press = ({ clientX, clientY, currentTarget }: PointerEvent<HTMLDivElement>) => {
    const { left, top } = currentTarget.getBoundingClientRect();
    const [x, y] = [clientX - left, clientY - top];
    if (x >= currentTarget.clientWidth || y >= currentTarget.clientHeight) {
      // En la barra de desplazamiento.
      return;
    }
    const { row, column } = hitAt(viewOf(currentTarget), x, y);
    if (row !== null || column !== null) {
      const cell = areaAt(layout.merged, { row: row ?? 1, column: column ?? 1 });
      onPick(cell.top, cell.left);
    }
  };

  return (
    <div className="sheet" role="group" aria-label={name}>
      <div className="grid" ref={box} onScroll={onScroll} onPointerDown={press}>
        <div style={{ width: HEAD_WIDTH + columns.total, height: HEAD_HEIGHT + rows.total }}>
          <canvas ref={paper} />
        </div>
      </div>
      <canvas className="marks" ref={changes} />
      <canvas className="marks" ref={marks} hidden={chosen === null} />
    </div>
  );
}
