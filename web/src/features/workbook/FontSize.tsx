import { useRef, useState } from "react";
import { Icon } from "../../shared/Icon";
import { Menu } from "../../shared/Menu";
import { SIZES, sizeFrom, sizeText } from "./formatButtons";

interface Props {
  points: number | null;
  disabled: boolean;
  onChoose: (points: number) => void;
}

/** El tamaño de la letra: se elige de la lista o se escribe. */
export function FontSize({ points, disabled, onChoose }: Props) {
  const [typed, setTyped] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);
  const owner = useRef<Element | null>(null);

  const finish = (text: string | null) => {
    setTyped(null);
    const size = text === null ? null : sizeFrom(text);
    if (size !== null && size !== points) {
      onChoose(size);
    }
    // El teclado vuelve a la hoja.
    if (owner.current instanceof HTMLElement) {
      owner.current.focus({ preventScroll: true });
    }
  };

  return (
    <span className="field size">
      <input
        ref={field}
        aria-label="Tamaño de la letra"
        title="Tamaño de la letra"
        disabled={disabled}
        value={typed ?? (points === null ? "" : sizeText(points))}
        // La cinta no deja que un clic quite el teclado a la hoja; aquí sí hace falta.
        onPointerDown={() => {
          if (document.activeElement !== field.current) {
            owner.current = document.activeElement;
            field.current?.focus();
          }
        }}
        onFocus={(event) => event.target.select()}
        onBlur={() => setTyped(null)}
        onChange={(event) => setTyped(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === "Tab") {
            event.preventDefault();
            finish(typed);
          } else if (event.key === "Escape") {
            finish(null);
          }
        }}
      />
      <Menu
        name="Elegir el tamaño"
        className="chevron"
        disabled={disabled}
        face={<Icon name="chevron" />}
      >
        {(close) =>
          SIZES.map((size) => (
            <button
              key={size}
              className="menu-item"
              aria-pressed={size === points}
              onClick={() => {
                close();
                onChoose(size);
              }}
            >
              {size}
            </button>
          ))
        }
      </Menu>
    </span>
  );
}
