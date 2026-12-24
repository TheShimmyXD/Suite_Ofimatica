import { cleanup, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { alertOf, buttonsOf, focusOf, TYPED } from "../../test/excelValidation";
import { sendKeys } from "../../test/sendKeys";
import { AlertDialog } from "./AlertDialog";

afterEach(cleanup);

const ALERTS = TYPED.filter(
  ([, , steps, seen]) => steps.length === 1 && seen[0]?.focus !== undefined,
)
  // "Hay referencias circulares" no es de la validación.
  .filter(([, , steps]) => steps[0] !== "=B2~");
const labels = () => screen.getAllByRole("button").map((button) => button.textContent);

describe("el aviso", () => {
  it.each(ALERTS)("%s!%s con %s trae los botones de Excel", (_sheet, _spot, _keys, seen) => {
    render(<AlertDialog alert={alertOf(seen[0]!)} onAnswer={vi.fn()} />);
    expect(labels()).toEqual(buttonsOf(seen[0]!));
    expect(document.activeElement?.textContent).toBe(focusOf(seen[0]!));
  });

  it.each([
    ["stop", "r", "retry"],
    ["stop", "{ESC}", "cancel"],
    ["warning", "s", "accept"],
    ["warning", "N", "retry"],
    ["information", "{ESC}", "cancel"],
  ] as const)("%s con %s responde %s", (severity, keys, answer) => {
    const onAnswer = vi.fn();
    render(<AlertDialog alert={{ severity, title: "Ojo", text: "" }} onAnswer={onAnswer} />);
    sendKeys(keys);
    expect(onAnswer.mock.calls).toEqual([[answer]]);
  });

  it("Tab y las flechas dan la vuelta por los botones, y nada sale del aviso", () => {
    const outside = vi.fn();
    window.addEventListener("keydown", outside);
    render(<AlertDialog alert={{ severity: "warning", title: "", text: "" }} onAnswer={vi.fn()} />);
    const seen = ["{TAB}", "{TAB}", "+{TAB}", "{LEFT}", "x"].map((keys) => {
      sendKeys(keys);
      return document.activeElement?.textContent;
    });
    window.removeEventListener("keydown", outside);
    expect(seen).toEqual(["Cancelar", "Sí", "Cancelar", "No", "No"]);
    expect(outside).not.toHaveBeenCalled();
  });

  it("al cerrarse devuelve el teclado a donde estaba", () => {
    const dialog = (
      <AlertDialog alert={{ severity: "stop", title: "", text: "" }} onAnswer={vi.fn()} />
    );
    const both = (more: ReactNode) => (
      <>
        <input aria-label="antes" />
        {more}
      </>
    );
    const { rerender } = render(both(null));
    screen.getByLabelText("antes").focus();
    rerender(both(dialog));
    expect(document.activeElement?.textContent).toBe("Reintentar");
    rerender(both(null));
    expect(document.activeElement).toBe(screen.getByLabelText("antes"));
  });
});
