import { useEffect, useEffectEvent, useMemo, useRef, type RefObject } from "react";
import type { SheetPair } from "../../api/comparing";
import type { Theme } from "../../shared/theme/useTheme";
import { HEAD_HEIGHT, HEAD_WIDTH } from "../workbook/panes";
import { changeAt, otherSide, type Change, type Side } from "./changes";
import { SideGrid } from "./SideGrid";
import { scrollAcross, scrollToCenter, type Rail } from "./tiedScroll";
import { axesFor, type ShownPair, type SideAxes } from "./useComparison";

interface Props {
  shown: ShownPair;
  pair: SheetPair;
  /** Los que se ven, según su clase. */
  changes: Change[];
  chosen: Change | null;
  names: Record<Side, string>;
  zoom: number;
  theme: Theme;
  onChoose: (change: Change) => void;
}

const rowsOf = ({ rows, layout }: SideAxes): Rail => ({ axis: rows, frozen: layout.frozen_rows });
const columnsOf = ({ columns, layout }: SideAxes): Rail => ({
  axis: columns,
  frozen: layout.frozen_columns,
});

/** Las dos versiones de una hoja, que se desplazan juntas. */
export function SidePair(props: Props) {
  const { shown, pair, changes, chosen, names, zoom, theme, onChoose } = props;
  const scale = zoom / 100;
  const axes = useMemo(
    () => ({ old: axesFor(shown.old, scale), new: axesFor(shown.new, scale) }),
    [shown, scale],
  );
  const oldBox = useRef<HTMLDivElement>(null);
  const newBox = useRef<HTMLDivElement>(null);
  const boxes: Record<Side, RefObject<HTMLDivElement | null>> = { old: oldBox, new: newBox };
  // Dónde se dejó cada hoja al moverla desde aquí: ese aviso no vuelve a mover la otra.
  const placed = useRef<Record<Side, { top: number; left: number } | null>>({
    old: null,
    new: null,
  });

  const tints = useMemo(() => {
    const own = changes.filter((change) => change.pair === shown.pair);
    const of = (side: Side) =>
      own.flatMap(({ kind, [side]: area }) => (area === null ? [] : [{ kind, area }]));
    return { old: of("old"), new: of("new") };
  }, [changes, shown.pair]);

  const place = (side: Side, top: number, left: number) => {
    const scroller = boxes[side].current;
    if (scroller !== null) {
      scroller.scrollTop = top;
      scroller.scrollLeft = left;
      // Lo que quedó de verdad: el navegador lo recorta al final de la hoja.
      placed.current[side] = { top: scroller.scrollTop, left: scroller.scrollLeft };
    }
  };
  const follow = (from: Side) => {
    const scroller = boxes[from].current;
    if (scroller === null) {
      return;
    }
    const to = otherSide(from);
    const down = { old: rowsOf(axes.old), new: rowsOf(axes.new) };
    const across = { old: columnsOf(axes.old), new: columnsOf(axes.new) };
    place(
      to,
      scrollAcross(down, pair.rows, from, to, scroller.scrollTop),
      scrollAcross(across, pair.columns, from, to, scroller.scrollLeft),
    );
  };
  const scrolled = (side: Side) => {
    const [scroller, known] = [boxes[side].current, placed.current[side]];
    const isOwn =
      scroller !== null && known?.top === scroller.scrollTop && known.left === scroller.scrollLeft;
    if (!isOwn) {
      placed.current[side] = null;
      follow(side);
    }
  };

  const reveal = useEffectEvent(() => {
    if (chosen === null || chosen.pair !== shown.pair) {
      return;
    }
    const show = (side: Side) => {
      const [scroller, area] = [boxes[side].current, chosen[side]];
      if (scroller === null || area === null) {
        return;
      }
      const { scrollTop, scrollLeft, clientWidth, clientHeight } = scroller;
      const [width, height] = [clientWidth - HEAD_WIDTH, clientHeight - HEAD_HEIGHT];
      place(
        side,
        scrollToCenter(rowsOf(axes[side]), area.top, scrollTop, height),
        scrollToCenter(columnsOf(axes[side]), area.left, scrollLeft, width),
      );
    };
    const first = chosen.new === null ? "old" : "new";
    show(first);
    follow(first);
    // Con filas de otro alto, la segunda pudo quedar fuera.
    show(otherSide(first));
  });
  useEffect(() => reveal(), [chosen, axes]);

  const grid = (side: Side) => (
    <SideGrid
      box={boxes[side]}
      sheet={shown[side]}
      axes={axes[side]}
      scale={scale}
      theme={theme}
      tints={tints[side]}
      chosen={chosen?.pair === shown.pair ? chosen[side] : null}
      name={names[side]}
      onScroll={() => scrolled(side)}
      onPick={(row, column) => {
        const found = changeAt(changes, shown.pair, side, row, column);
        if (found >= 0) {
          onChoose(changes[found]);
        }
      }}
    />
  );
  return (
    <div className="side-pair">
      {grid("old")}
      {grid("new")}
    </div>
  );
}
