import { describe, expect, it, vi } from "vitest";
import { PictureStore, type Picture } from "./pictureStore";

const PICTURE = { width: 2, height: 2 } as Picture;

describe("PictureStore", () => {
  it("pide cada imagen una sola vez y avisa cuando llega", async () => {
    const load = vi.fn(() => Promise.resolve(PICTURE));
    const store = new PictureStore(load);
    const listener = vi.fn();
    store.subscribe(listener);
    expect(store.get("a.png")).toBeUndefined();
    expect(store.get("a.png")).toBeUndefined();
    await vi.waitFor(() => expect(listener).toHaveBeenCalledOnce());
    expect(store.get("a.png")).toBe(PICTURE);
    expect(load).toHaveBeenCalledOnce();
  });

  it("la que no se puede mostrar queda en null y no se vuelve a pedir", async () => {
    const load = vi.fn(() => Promise.reject(new Error("EMF")));
    const store = new PictureStore(load);
    store.get("a.emf");
    await vi.waitFor(() => expect(store.get("a.emf")).toBeNull());
    expect(load).toHaveBeenCalledOnce();
  });
});
