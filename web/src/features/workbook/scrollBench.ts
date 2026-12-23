// Banco de fluidez: recorre el libro abierto y anota cada cuadro. main.tsx solo lo carga si
// bench/scroll_window.py dejó su marca; el resultado son tiempos, sin nada del libro.
import type { SheetLayout } from "../../api/types";
import { columnLetters } from "../../shared/references";
import { axesOf } from "./axis";
import { blocksOf } from "./cellStore";
import { areaOf, panesOf } from "./panes";

const OPTIONS_KEY = "scroll-bench";
const RESULT_KEY = "scroll-bench-result";
// Girar la rueda muy rápido: unos cinco renglones por cuadro.
const PIXELS_PER_MS = 6;
const JUMPS = 20;
const IDLE_FRAMES = 60;
// Pasos cortos, en píxeles hacia abajo y a la derecha, con los que se busca un resto mal pintado.
const STEPS = [
  [37, 0],
  [0, 53],
  [211, 0],
  [-90, 0],
  [0, 170],
  [64, 31],
  [0, -75],
  [-40, -20],
  [1, 1],
];
const SETTLE_MS = 1500;
const WAIT_MS = 20_000;

/** Lo que pide el banco: qué hojas (ninguna: todas) y si compara píxeles en vez de medir. */
interface Options {
  sheets: number[];
  check: boolean;
  /** En porcentaje; null es el guardado en cada hoja. */
  zoom: number | null;
}

/** Un recorrido de una hoja: lo que duró cada cuadro y cuántos salieron con celdas sin llegar. */
interface Pass {
  sheet: number;
  kind: "down" | "right" | "jump";
  intervals: number[];
  draws: number[];
  blank: number;
}

const nextFrame = window.requestAnimationFrame.bind(window);
const frame = () => new Promise<number>((resolve) => nextFrame(resolve));
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** Si algún bloque a la vista no ha llegado. Los que llegaron, por su primera celda ("A65"). */
export function isBlank(
  layout: SheetLayout,
  box: Pick<HTMLElement, "scrollTop" | "scrollLeft" | "clientWidth" | "clientHeight">,
  arrived: Set<string>,
): boolean {
  const { scrollTop, scrollLeft, clientWidth: width, clientHeight: height } = box;
  const { rows, columns } = axesOf(layout);
  const scale = layout.zoom / 100;
  const axes = { rows: rows.scaled(scale), columns: columns.scaled(scale) };
  const view = { ...axes, layout, scrollTop, scrollLeft, width, height };
  return panesOf(view)
    .flatMap((pane) => blocksOf(areaOf(pane)))
    .some(({ top, left }) => !arrived.has(`${columnLetters(left)}${top}`));
}

class ScrollBench {
  private readonly passes: Pass[] = [];
  private readonly requests: number[] = [];
  private readonly waits: number[] = [];
  // Por la posición de su pestaña, que no cuenta las hojas ocultas.
  private readonly layouts = new Map<number, SheetLayout>();
  private latest: SheetLayout | null = null;
  private readonly arrived = new Set<string>();
  private draws: number[] = [];

  constructor(private readonly options: Options) {}

  /** Mira pasar las respuestas de la API y mide cada pintado, sin cambiar lo que hacen. */
  listen(): void {
    const send = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const start = performance.now();
      const response = await send(input, init);
      const url = input instanceof Request ? input.url : String(input);
      // La ruta que termina en la hoja es la de sus medidas.
      const first = /area=([A-Z]+\d+):/.exec(url)?.[1];
      if (first !== undefined) {
        void response
          .clone()
          .arrayBuffer()
          .then(() => {
            this.requests.push(performance.now() - start);
            this.arrived.add(first);
          });
      } else if (/sheets\/\d+$/.test(url)) {
        const layout = (await response.json()) as SheetLayout;
        // La hoja se abre con el zoom que pide el banco, como si fuera el guardado.
        this.latest = { ...layout, zoom: this.options.zoom ?? layout.zoom };
        return Response.json(this.latest);
      }
      return response;
    };
    window.requestAnimationFrame = (callback) =>
      nextFrame((time) => {
        const start = performance.now();
        callback(time);
        this.draws.push(performance.now() - start);
      });
  }

  async run(): Promise<object> {
    await until(() => tabs().length > 0 && grid() !== null);
    await sleep(SETTLE_MS);
    const idle = await this.measureIdle();
    const all = tabs().flatMap((tab, index) => (tab.disabled ? [] : [index]));
    const chosen = all.filter((sheet) => this.options.sheets.includes(sheet));
    const sheets = chosen.length > 0 ? chosen : all;
    // La primera ya está abierta: se sale de ella para empezar todas sin celdas traídas.
    await this.choose(all.find((sheet) => sheet !== sheets[0]) ?? sheets[0]);
    if (this.options.check) {
      return this.compare(sheets);
    }
    for (const sheet of sheets) {
      await this.choose(sheet);
      await this.walk(sheet, "down");
      await this.walk(sheet, "right");
    }
    const tallest = sheets.reduce((best, sheet) =>
      this.layoutOf(sheet).rows > this.layoutOf(best).rows ? sheet : best,
    );
    await this.choose(all.find((sheet) => sheet !== tallest) ?? tallest);
    await this.choose(tallest);
    await this.jump(tallest);
    const { clientWidth: width, clientHeight: height } = scroller();
    const { passes, requests, waits } = this;
    return { width, height, scale: window.devicePixelRatio, idle, passes, requests, waits };
  }

  /** Dónde difiere lo corrido de lo mismo pintado entero. */
  private async compare(sheets: number[]): Promise<object> {
    const different: object[] = [];
    let compared = 0;
    for (const sheet of sheets) {
      await this.choose(sheet);
      const box = scroller();
      for (const [step, [down, right]] of STEPS.entries()) {
        box.scrollTop += down;
        box.scrollLeft += right;
        await until(() => !isBlank(this.layoutOf(sheet), box, this.arrived));
        // Las celdas de alrededor también repintan al llegar: se espera y se corre otra vez.
        await sleep(60);
        box.scrollTop += Math.sign(down) * 7;
        box.scrollLeft += Math.sign(right) * 7;
        await frame();
        await frame();
        const slid = pixels();
        // Un canvas borrado obliga a pintar todo.
        canvas().width = 0;
        box.dispatchEvent(new Event("scroll"));
        await frame();
        await frame();
        const whole = pixels();
        const spots = [...slid.keys()].filter((i) => slid[i] !== whole[i]);
        if (spots.length > 0) {
          const across = spots.map((i) => i % canvas().width);
          const down = spots.map((i) => Math.floor(i / canvas().width));
          const ends = (all: number[]) => [Math.min(...all), Math.max(...all)];
          const most = Math.max(...spots.map((i) => colorGap(slid[i], whole[i])));
          different.push({
            sheet,
            step,
            count: spots.length,
            x: ends(across),
            y: ends(down),
            most,
          });
        }
        compared += 1;
      }
    }
    return { compared, different };
  }

  private async measureIdle(): Promise<number[]> {
    const times = [await frame()];
    while (times.length <= IDLE_FRAMES) {
      times.push(await frame());
    }
    return times.slice(1).map((time, i) => time - times[i]);
  }

  private layoutOf(sheet: number): SheetLayout {
    const layout = this.layouts.get(sheet);
    if (layout === undefined) {
      throw new Error("No llegaron las medidas de la hoja.");
    }
    return layout;
  }

  /** Abre la hoja con el clic de su pestaña y espera a que se vean sus celdas. */
  private async choose(sheet: number): Promise<void> {
    if (tabs()[sheet].ariaSelected !== "true") {
      this.arrived.clear();
      tabs()[sheet].click();
      await until(() => tabs()[sheet].ariaSelected === "true" && grid() !== null);
    }
    if (this.latest !== null) {
      this.layouts.set(sheet, this.latest);
    }
    await until(() => !isBlank(this.layoutOf(sheet), scroller(), this.arrived));
  }

  private begin(sheet: number, kind: Pass["kind"]): Pass {
    const pass: Pass = { sheet, kind, intervals: [], draws: [], blank: 0 };
    this.draws = pass.draws;
    this.passes.push(pass);
    return pass;
  }

  /** De punta a punta a velocidad fija: si un cuadro se demora, el siguiente salta más. */
  private async walk(sheet: number, kind: "down" | "right"): Promise<void> {
    const box = scroller();
    const side = kind === "down" ? "scrollTop" : "scrollLeft";
    const distance =
      kind === "down" ? box.scrollHeight - box.clientHeight : box.scrollWidth - box.clientWidth;
    const pass = this.begin(sheet, kind);
    const start = await frame();
    for (let last = start, gone = 0; gone < distance;) {
      gone = Math.min((last - start + 1) * PIXELS_PER_MS, distance);
      box[side] = gone;
      const now = await frame();
      pass.intervals.push(now - last);
      pass.blank += Number(isBlank(this.layoutOf(sheet), box, this.arrived));
      last = now;
    }
    this.draws = [];
    box[side] = 0;
    await frame();
  }

  /** Como arrastrar la barra: a un sitio lejano, y cuánto tarda en verse lo que hay ahí. */
  private async jump(sheet: number): Promise<void> {
    const box = scroller();
    const pass = this.begin(sheet, "jump");
    for (let turn = 1; turn <= JUMPS; turn += 1) {
      box.scrollTop = ((turn * 0.618) % 1) * (box.scrollHeight - box.clientHeight);
      const start = performance.now();
      const waits = isBlank(this.layoutOf(sheet), box, this.arrived);
      let last = await frame();
      while (isBlank(this.layoutOf(sheet), box, this.arrived)) {
        const now = await frame();
        pass.intervals.push(now - last);
        pass.blank += 1;
        last = now;
      }
      if (waits) {
        this.waits.push(performance.now() - start);
      }
      await sleep(100);
    }
  }
}

const tabs = () => [...document.querySelectorAll<HTMLButtonElement>("footer [role=tab]")];
const canvas = () => scroller().querySelector("canvas")!;

function pixels(): Uint32Array {
  const { width, height } = canvas();
  return new Uint32Array(canvas().getContext("2d")!.getImageData(0, 0, width, height).data.buffer);
}

/** Lo más que difieren dos píxeles en uno de sus canales, de 0 a 255. */
function colorGap(one: number, other: number): number {
  const channel = (dot: number, shift: number) => (dot >>> shift) & 255;
  return Math.max(...[0, 8, 16].map((by) => Math.abs(channel(one, by) - channel(other, by))));
}

const grid = () => document.querySelector<HTMLElement>("[data-testid=grid]");

function scroller(): HTMLElement {
  const box = grid();
  if (box === null) {
    throw new Error("No hay ninguna hoja a la vista.");
  }
  return box;
}

async function until(ready: () => boolean): Promise<void> {
  const deadline = performance.now() + WAIT_MS;
  while (!ready()) {
    if (performance.now() > deadline) {
      throw new Error("La hoja no apareció a tiempo.");
    }
    await frame();
  }
  await frame();
}

export async function runScrollBench(): Promise<void> {
  const bench = new ScrollBench(JSON.parse(localStorage.getItem(OPTIONS_KEY)!) as Options);
  bench.listen();
  let result: object;
  try {
    result = await bench.run();
  } catch (error) {
    result = { error: error instanceof Error ? error.message : "Error desconocido." };
  }
  localStorage.setItem(RESULT_KEY, JSON.stringify(result));
}
