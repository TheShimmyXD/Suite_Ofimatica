import { act, renderHook } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import type { ApiSession, Edited } from "../../api/types";
import { cell, edited } from "../../test/sampleBook";
import type { CellEditing } from "./useCellEditing";
import { useStructure } from "./useStructure";
import type { Workbook } from "./useWorkbook";

const API: ApiSession = { port: 1, token: "t", error: null };

it.each([true, false])(
  "un cambio que no mueve lo elegido va después de lo que se escribía, si se admite: %s",
  async (isAdmitted) => {
    const steps: string[] = [];
    const editing = {
      finish: () => {
        steps.push("escrito");
        return Promise.resolve(isAdmitted);
      },
    } as unknown as CellEditing;
    const change = vi.fn((order: (api: ApiSession) => Promise<Edited>) => {
      steps.push("cambio");
      return order(API);
    });
    const workbook = { sheet: { index: 0 }, change } as unknown as Workbook;
    const { result } = renderHook(() => useStructure(workbook, editing));
    const order = () => Promise.resolve(edited(cell(1, 1)));
    expect(await act(() => result.current.keep(order))).toBe(isAdmitted);
    expect(steps).toEqual(isAdmitted ? ["escrito", "cambio"] : ["escrito"]);
  },
);
