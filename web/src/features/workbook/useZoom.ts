import { useState } from "react";
import type { Workbook } from "./useWorkbook";

const NORMAL_ZOOM = 100;

/** El zoom de la hoja a la vista, en porcentaje. Se abre con el guardado y cada hoja lleva el suyo. */
export function useZoom({ sheet }: Workbook): [number, (zoom: number) => void] {
  const [chosen, setChosen] = useState<Record<string, number>>({});
  const key = sheet?.key ?? "";
  const change = (zoom: number) => setChosen((now) => ({ ...now, [key]: zoom }));
  return [chosen[key] ?? sheet?.layout.zoom ?? NORMAL_ZOOM, change];
}
