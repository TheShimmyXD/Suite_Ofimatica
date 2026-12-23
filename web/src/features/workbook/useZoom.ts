import { useState } from "react";
import type { BookView } from "../../api/types";
import type { Workbook } from "./useWorkbook";

const NORMAL_ZOOM = 100;

/** El zoom de la hoja a la vista, en porcentaje. Se abre con el guardado y cada hoja lleva el suyo. */
export function useZoom({ book, sheet }: Workbook): [number, (zoom: number) => void] {
  const [chosen, setChosen] = useState({
    book: null as BookView | null,
    bySheet: {} as Record<number, number>,
  });
  const index = sheet?.index ?? -1;
  const own = chosen.book === book ? chosen.bySheet[index] : undefined;
  const change = (zoom: number) =>
    setChosen((now) => ({
      book,
      bySheet: { ...(now.book === book ? now.bySheet : {}), [index]: zoom },
    }));
  return [own ?? sheet?.layout.zoom ?? NORMAL_ZOOM, change];
}
