// Parte un texto en las líneas que caben en el ancho de su celda.

export interface Line {
  text: string;
  /** Cierra un párrafo: un texto justificado no la estira. */
  ends: boolean;
}

type Measure = (text: string) => number;

export function wrapText(text: string, width: number, measure: Measure): Line[] {
  return text.split(/\r\n|\r|\n/).flatMap((paragraph) => wrapParagraph(paragraph, width, measure));
}

function wrapParagraph(paragraph: string, width: number, measure: Measure): Line[] {
  if (measure(paragraph) <= width) {
    return [{ text: paragraph, ends: true }];
  }
  const lines: string[] = [];
  let line = "";
  // Cada palabra lleva los espacios que la siguen: al final de una línea no cuentan.
  for (const word of paragraph.match(/\s*\S+\s*/g) ?? [paragraph]) {
    if (line !== "" && measure((line + word).trimEnd()) > width) {
      lines.push(line.trimEnd());
      line = "";
    }
    line += word;
    while (measure(line.trimEnd()) > width && line.trimEnd().length > 1) {
      const fits = fittingLength(line, width, measure);
      lines.push(line.slice(0, fits));
      line = line.slice(fits);
    }
  }
  lines.push(line.trimEnd());
  return lines.map((item, index) => ({ text: item, ends: index === lines.length - 1 }));
}

/** Cuántas letras caben; al menos una. Búsqueda binaria. */
function fittingLength(text: string, width: number, measure: Measure): number {
  let low = 1;
  let high = text.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (measure(text.slice(0, middle)) <= width) {
      low = middle;
    } else {
      high = middle - 1;
    }
  }
  return low;
}
