// Reparte en líneas el texto de una forma, que puede llevar varios formatos en la misma línea.
import type { Run, TextBox } from "../../api/types";

export interface Piece {
  run: Run;
  text: string;
  width: number;
}

export interface TextLine {
  pieces: Piece[];
  align: string;
  width: number;
  /** De la parte de arriba de la línea a la base de las letras, y su alto. */
  ascent: number;
  height: number;
}

type Measure = (run: Run, text: string) => number;

// Las medidas de Calibri, y de Carlito: lo que va sobre la base y lo que va debajo.
const ASCENT = 0.952;
const DESCENT = 0.269;

/** width es el ancho libre del cuadro. Cada palabra lleva los espacios que la siguen. */
export function textLines(box: TextBox, width: number, measure: Measure): TextLine[] {
  const room = box.wrap ? width : Infinity;
  return box.paragraphs.flatMap(({ runs, align, size }) => {
    const lines: TextLine[] = [];
    let pieces: Piece[] = [];
    let used = 0;
    const close = (fallback: number) => {
      lines.push(lineOf(pieces, align, fallback, measure));
      pieces = [];
      used = 0;
    };
    const add = (run: Run, text: string) => {
      const last = pieces[pieces.length - 1];
      if (last?.run === run) {
        last.text += text;
        last.width = measure(run, last.text);
      } else {
        pieces.push({ run, text, width: measure(run, text) });
      }
      used = pieces.reduce((sum, piece) => sum + piece.width, 0);
    };
    for (const run of runs) {
      if (run.text === "\n") {
        close(run.size);
        continue;
      }
      for (const word of run.text.match(/\S+\s*|\s+/g) ?? []) {
        if (pieces.length > 0 && used + measure(run, word.trimEnd()) > room) {
          close(run.size);
        }
        add(run, word);
      }
    }
    close(runs[runs.length - 1]?.size ?? size);
    return lines;
  });
}

function lineOf(pieces: Piece[], align: string, fallback: number, measure: Measure): TextLine {
  const last = pieces[pieces.length - 1];
  if (last !== undefined) {
    // Los espacios del final no cuentan al alinear.
    last.text = last.text.trimEnd();
    last.width = measure(last.run, last.text);
  }
  const size = pieces.length > 0 ? Math.max(...pieces.map(({ run }) => run.size)) : fallback;
  const width = pieces.reduce((sum, piece) => sum + piece.width, 0);
  return { pieces, align, width, ascent: size * ASCENT, height: size * (ASCENT + DESCENT) };
}
