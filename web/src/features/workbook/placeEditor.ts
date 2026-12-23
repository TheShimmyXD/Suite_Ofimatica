// Pone el editor justo sobre su celda, con su letra. Se corre en cada cuadro, sin React.
import type { Area } from "../../api/types";
import { fontOf, TEXT_MARGIN } from "./paintText";
import { areaOf, boxOf, HEAD_HEIGHT, HEAD_WIDTH, type Pane, type View } from "./panes";
import type { SheetStyle } from "./zoom";

export function placeEditor(
  editor: HTMLTextAreaElement,
  view: View,
  panes: Pane[],
  cell: Area,
  style: SheetStyle | undefined,
  isOpen: boolean,
): void {
  const look = editor.style;
  const pane = panes.find((item) => {
    const { top, left, bottom, right } = areaOf(item);
    return top <= cell.top && cell.top <= bottom && left <= cell.left && cell.left <= right;
  });
  // Cerrado también recibe las teclas: así la primera letra puede llevar tilde.
  const visible = isOpen && pane !== undefined;
  look.opacity = visible ? "1" : "0";
  look.pointerEvents = visible ? "auto" : "none";
  if (!visible) {
    Object.assign(look, { left: `${HEAD_WIDTH}px`, top: `${HEAD_HEIGHT}px`, width: "1px" });
    look.height = "1px";
    return;
  }
  const { left, top, width, height } = boxOf(view, pane, cell);
  if (style !== undefined) {
    look.font = fontOf(style);
    look.paddingInline = `${Math.round(TEXT_MARGIN * style.scale)}px`;
    look.lineHeight = `${style.line}px`;
    look.color = style.color ?? "#000000";
    look.backgroundColor = style.fill ?? "#ffffff";
    look.textDecoration = style.underline === null ? "none" : "underline";
  }
  look.whiteSpace = style?.wrap ? "pre-wrap" : "pre";
  Object.assign(look, { left: `${left}px`, top: `${top}px`, paddingTop: "0" });
  // Primero a la medida de la celda, y crece si el texto no cabe.
  Object.assign(look, { width: `${width - 1}px`, height: "0" });
  if (editor.scrollWidth > editor.clientWidth) {
    const room = Math.max(pane.columns.to - left, width - 1);
    look.width = `${Math.min(editor.scrollWidth + 2, room)}px`;
  }
  const spare = Math.max(height - 1 - editor.scrollHeight, 0);
  const share = { top: 0, center: 0.5 }[style?.vertical ?? "bottom"] ?? 1;
  look.paddingTop = `${Math.floor(spare * share)}px`;
  look.height = `${Math.max(height - 1, editor.scrollHeight)}px`;
  // Lo que asoma por debajo de los encabezados o de lo fijo no se ve.
  const [cutTop, cutLeft] = [pane.rows.from - top, pane.columns.from - left];
  look.clipPath =
    cutTop > 0 || cutLeft > 0
      ? `inset(${Math.max(cutTop, -2)}px -2px -2px ${Math.max(cutLeft, -2)}px)`
      : "none";
}
