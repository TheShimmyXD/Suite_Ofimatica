// Lo único que usa pdf.js. Se carga al abrir la pantalla de imprimir, no con la ventana.
import type { PDFPageProxy } from "pdfjs-dist";

export interface OpenPage {
  /** En puntos de PDF. */
  width: number;
  height: number;
  /** Se pinta con ese ancho en píxeles. La que se cancela no avisa de un error. */
  paint: (canvas: HTMLCanvasElement, width: number) => { done: Promise<void>; stop: () => void };
  close: () => void;
}

const load = async () => {
  const [pdf, { default: worker }] = await Promise.all([
    import("pdfjs-dist"),
    import("pdfjs-dist/build/pdf.worker.min.mjs?url"),
  ]);
  pdf.GlobalWorkerOptions.workerSrc = worker;
  return pdf;
};

const paintOn = (page: PDFPageProxy, canvas: HTMLCanvasElement, width: number) => {
  const viewport = page.getViewport({ scale: width / page.getViewport({ scale: 1 }).width });
  canvas.width = Math.round(viewport.width);
  canvas.height = Math.round(viewport.height);
  const task = page.render({ canvas, viewport });
  const done = task.promise.catch((reason: unknown) => {
    if (!(reason instanceof Error && reason.name === "RenderingCancelledException")) {
      throw reason;
    }
  });
  return { done, stop: () => task.cancel() };
};

/** Abre un PDF de una sola página. */
export async function openPage(raw: Uint8Array): Promise<OpenPage> {
  const pdf = await load();
  // pdf.js se queda con los bytes que recibe: van en una copia.
  const task = pdf.getDocument({ data: raw.slice() });
  const page = await (await task.promise).getPage(1);
  const { width, height } = page.getViewport({ scale: 1 });
  return {
    width,
    height,
    paint: (canvas, pixels) => paintOn(page, canvas, pixels),
    close: () => void task.destroy(),
  };
}
