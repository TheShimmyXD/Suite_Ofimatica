// Parte un texto en las líneas que caben en el ancho de su celda.

export interface Line {
  text: string;
  /** Dónde empieza en el texto entero: así se sabe qué tramos lleva. */
  start: number;
  /** Cierra un párrafo: un texto justificado no la estira. */
  ends: boolean;
}

/** Cuánto mide un pedazo, que empieza en start. */
export type Measure = (text: string, start: number) => number;

export function wrapText(text: string, width: number, measure: Measure): Line[] {
  let start = 0;
  // En los lugares impares van los saltos de línea.
  return text.split(/(\r\n|\r|\n)/).flatMap((part, index) => {
    const lines = index % 2 === 0 ? wrapParagraph(part, start, width, measure) : [];
    start += part.length;
    return lines;
  });
}

function wrapParagraph(paragraph: string, from: number, width: number, measure: Measure): Line[] {
  if (measure(paragraph, from) <= width) {
    return [{ text: paragraph, start: from, ends: true }];
  }
  const lines: Line[] = [];
  let line = "";
  let start = from;
  const close = (text: string, length: number) => {
    lines.push({ text, start, ends: false });
    start += length;
  };
  // Cada palabra lleva los espacios que la siguen: al final de una línea no cuentan.
  for (const word of paragraph.match(/\s*\S+\s*/g) ?? [paragraph]) {
    if (line !== "" && measure((line + word).trimEnd(), start) > width) {
      close(line.trimEnd(), line.length);
      line = "";
    }
    line += word;
    while (measure(line.trimEnd(), start) > width && line.trimEnd().length > 1) {
      const fits = fittingLength(line, start, width, measure);
      close(line.slice(0, fits), fits);
      line = line.slice(fits);
    }
  }
  lines.push({ text: line.trimEnd(), start, ends: true });
  return lines;
}

/** Cuántas letras caben; al menos una. Búsqueda binaria. */
function fittingLength(text: string, start: number, width: number, measure: Measure): number {
  let low = 1;
  let high = text.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (measure(text.slice(0, middle), start) <= width) {
      low = middle;
    } else {
      high = middle - 1;
    }
  }
  return low;
}
