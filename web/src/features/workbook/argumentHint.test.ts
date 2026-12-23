import { describe, expect, it } from "vitest";
import { HELPS } from "../../test/excelHelps";
import { hintAt } from "./argumentHint";

/** El argumento marcado con |; el cursor va al final de lo escrito. */
const marked = (text: string, caret = text.length) =>
  hintAt(text, caret, HELPS)?.forms.map(({ parts, at }) =>
    parts.map((part, i) => (i === at ? `|${part}|` : part)).join("; "),
  );

describe("argumentos a la vista", () => {
  // Leído de la ventana de Excel el 2026-12-23.
  it.each([
    ["=SUMA(", ["|número1|; [número2]; ..."]],
    [
      "=AGREGAR(1;4;",
      ["núm_función; opciones; |matriz|; [k]", "núm_función; opciones; |ref1|; ref2; [ref3]; ..."],
    ],
    [
      "=INDICE(",
      ["|matriz|; núm_fila; [núm_columna]", "|ref|; núm_fila; [núm_columna]; [núm_área]"],
    ],
  ])("%s como Excel", (text, forms) => {
    expect(marked(text)).toEqual(forms);
  });

  it("sigue al cursor y a la función de más adentro", () => {
    expect(marked("=SI(A1>0;SUMA(1;2);3)", 9)?.[0]).toMatch(/lógica; \|.*verdadero\]?\|; /);
    expect(hintAt("=SI(A1>0;SUMA(1;2);3)", 16, HELPS)?.name).toBe("SUMA");
    expect(hintAt("=suma((A1", 9, HELPS)?.name).toBe("SUMA");
  });

  it("no cuenta los ; de un texto, una matriz ni una tabla", () => {
    expect(marked('=BUSCARV("a;b";{1;2};')?.[0]).toContain("|indicador_columnas|");
    expect(marked("=BUSCARV(Ventas[[#Datos];[Mes]];")?.[0]).toContain("|matriz_tabla|");
  });

  it("los que se repiten marcan los puntos, y si sobran no se marca ninguno", () => {
    expect(marked("=SUMA(1;2;3;4")).toEqual(["número1; [número2]; |...|"]);
    expect(marked("=ABS(1;2")).toEqual(["número"]);
  });

  it("nada fuera de una función, en un texto suelto ni en una que no se conoce", () => {
    expect(hintAt("=SUMA(1)", 8, HELPS)).toBeNull();
    expect(hintAt("SUMA(", 5, HELPS)).toBeNull();
    expect(hintAt("=NOEXISTE(", 10, HELPS)).toBeNull();
  });
});
