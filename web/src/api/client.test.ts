import { afterEach, describe, expect, it, vi } from "vitest";
import { ProtectedSheet, RefusedEntry, workbookApi } from "./client";
import { protectionApi } from "./protection";

const SESSION = { port: 4321, token: "abc", error: null };
const answer = (body: unknown, status = 200) =>
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(body), { status }));

afterEach(() => {
  vi.restoreAllMocks();
});

describe("lo que la validación no admite", () => {
  it("llega con el aviso que hay que mostrar", async () => {
    const alert = { severity: "stop", title: "Ojo", text: "Va de 1 a 7." };
    answer({ detail: alert.text, alert }, 409);
    const refused: unknown = await workbookApi.edit(SESSION, 0, 1, 1, "9").catch((e: unknown) => e);
    expect(refused).toBeInstanceOf(RefusedEntry);
    expect(refused).toMatchObject({ message: alert.text, alert });
  });
});

describe("una hoja protegida", () => {
  it("lo que no deja hacer se distingue de un error", async () => {
    answer({ detail: "La hoja está protegida." }, 423);
    const refused: unknown = await workbookApi.edit(SESSION, 0, 1, 1, "9").catch((e: unknown) => e);
    expect(refused).toBeInstanceOf(ProtectedSheet);
    expect(refused).toMatchObject({ message: "La hoja está protegida." });
  });

  it("la clave va en el cuerpo y no en la dirección", async () => {
    const fetched = answer({});
    const typed = "abre";
    await protectionApi.unprotect(SESSION, 3, typed);
    const [url, init] = fetched.mock.calls[0];
    expect(String(url)).toMatch(/\/sheets\/3\/unprotect$/);
    expect(init?.body).toBe(JSON.stringify({ password: typed }));
  });
});

describe("workbookApi", () => {
  it("pide el rango con letras y con el token", async () => {
    const fetched = answer({ cells: [] });
    await workbookApi.cells(SESSION, 2, { top: 1, left: 27, bottom: 64, right: 42 });
    const [url, init] = fetched.mock.calls[0];
    expect(url).toBe("http://127.0.0.1:4321/api/workbook/sheets/2/cells?area=AA1:AP64");
    expect(new Headers(init?.headers).get("Authorization")).toBe("Bearer abc");
  });

  it("da a cada celda el aspecto que le toca", async () => {
    const [first, second] = [{ bold: true }, { bold: false }];
    answer({ cells: [{ look: 1 }, { look: null }, { look: 0 }], looks: [first, second] });
    const area = { top: 1, left: 1, bottom: 1, right: 3 };
    const cells = await workbookApi.cells(SESSION, 0, area);
    expect(cells.map(({ look }) => look)).toEqual([second, null, first]);
  });

  it("pide una imagen por su parte del libro", async () => {
    const fetched = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("abc"));
    const image = await workbookApi.image(SESSION, "xl/media/image 1.png");
    expect(image.size).toBe(3);
    expect(String(fetched.mock.calls[0][0])).toMatch(/\/images\?part=xl%2Fmedia%2Fimage%201\.png$/);
  });

  it("escribe y borra con la celda y el rango que tocan", async () => {
    const fetched = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(() => Promise.resolve(new Response("{}")));
    await workbookApi.edit(SESSION, 2, 5, 3, "=A1*2");
    await workbookApi.clear(SESSION, 2, { top: 1, left: 2, bottom: 4, right: 28 });
    await workbookApi.entry(SESSION, 2, 5, 3);
    const sent = fetched.mock.calls.map(([url, init]) => [
      String(url).split("/api/workbook")[1],
      init?.body,
    ]);
    expect(sent).toEqual([
      ["/sheets/2/edit", '{"row":5,"column":3,"text":"=A1*2","accepted":false}'],
      ["/sheets/2/clear", '{"area":"B1:AB4"}'],
      ["/sheets/2/entry?cell=C5", undefined],
    ]);
  });

  it("muestra el motivo que escribió la API", async () => {
    answer({ detail: "El archivo es una página web." }, 400);
    await expect(workbookApi.open(SESSION, "/tmp/a.xlsx")).rejects.toThrow("página web");
  });

  it("explica un token rechazado y una API que no arrancó", async () => {
    answer({}, 401);
    await expect(workbookApi.current(SESSION)).rejects.toThrow("token");
    const broken = { port: null, token: "", error: "No arrancó." };
    await expect(workbookApi.current(broken)).rejects.toThrow("No arrancó.");
  });
});
