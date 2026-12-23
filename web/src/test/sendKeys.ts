// Las teclas de los casos medidos, escritas como en SendKeys: {DOWN}, ^a, +{F4}, %=, ~.
import { fireEvent } from "@testing-library/react";

interface Stroke {
  key: string;
  ctrlKey: boolean;
  shiftKey: boolean;
  altKey: boolean;
}

const NAMES: Record<string, string> = {
  UP: "ArrowUp",
  DOWN: "ArrowDown",
  LEFT: "ArrowLeft",
  RIGHT: "ArrowRight",
  HOME: "Home",
  END: "End",
  PGUP: "PageUp",
  PGDN: "PageDown",
  TAB: "Tab",
  ENTER: "Enter",
  ESC: "Escape",
  BS: "Backspace",
  DEL: "Delete",
};

function strokesOf(keys: string): Stroke[] {
  return [...keys.matchAll(/([\^+%]*)(?:\{(.[^}]*?)(?: (\d+))?\}|(.))/gu)].flatMap(
    ([, held, name, times, char]) => {
      const key = name === undefined ? (char === "~" ? "Enter" : char) : (NAMES[name] ?? name);
      const stroke = {
        key,
        ctrlKey: held.includes("^"),
        shiftKey: held.includes("+"),
        altKey: held.includes("%"),
      };
      return Array.from({ length: Number(times ?? 1) }, () => stroke);
    },
  );
}

/** Lo que haría el navegador con una tecla que nadie atendió. */
function typeInto(field: HTMLTextAreaElement, { key, ctrlKey, altKey, shiftKey }: Stroke): void {
  const { selectionStart: start, selectionEnd: end, value } = field;
  const change = (from: number, to: number, text: string) => {
    const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!;
    setter.call(field, value.slice(0, from) + text + value.slice(to));
    field.setSelectionRange(from + text.length, from + text.length);
    fireEvent.input(field);
  };
  const last = value.length;
  const caret: Record<string, number> = {
    ArrowLeft: Math.max(start - 1, 0),
    ArrowRight: Math.min(end + 1, last),
    ArrowUp: 0,
    ArrowDown: last,
    Home: 0,
    End: last,
  };
  if (ctrlKey || altKey) {
    return;
  }
  if ([...key].length === 1) {
    change(start, end, key);
  } else if (key === "Backspace" && end > 0) {
    change(start === end ? start - 1 : start, end, "");
  } else if (key in caret && !shiftKey) {
    field.setSelectionRange(caret[key], caret[key]);
  }
}

/** Oprime las teclas una por una donde esté el foco. */
export function sendKeys(keys: string): void {
  for (const stroke of strokesOf(keys)) {
    const field = document.activeElement!;
    const isFree = fireEvent.keyDown(field, stroke);
    if (isFree && field instanceof HTMLTextAreaElement) {
      typeInto(field, stroke);
    }
    fireEvent.keyUp(document.activeElement!, stroke);
  }
}
