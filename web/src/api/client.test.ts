import { afterEach, describe, expect, it, vi } from "vitest";
import { workbookApi } from "./client";

const SESSION = { port: 4321, token: "abc", error: null };
const answer = (body: unknown, status = 200) =>
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(body), { status }));

afterEach(() => {
  vi.restoreAllMocks();
});

describe("workbookApi", () => {
  it("pide el rango con letras y con el token", async () => {
    const fetched = answer({ cells: [] });
    await workbookApi.cells(SESSION, 2, { top: 1, left: 27, bottom: 64, right: 42 });
    const [url, init] = fetched.mock.calls[0];
    expect(url).toBe("http://127.0.0.1:4321/api/workbook/sheets/2/cells?area=AA1:AP64");
    expect(new Headers(init?.headers).get("Authorization")).toBe("Bearer abc");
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
