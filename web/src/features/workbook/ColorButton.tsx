import { useState } from "react";
import { Icon, type IconName } from "../../shared/Icon";
import { Menu } from "../../shared/Menu";
import { colorCode, STANDARD_COLORS } from "./formatButtons";

interface Props {
  name: string;
  icon: IconName;
  /** El primero que pone, antes de elegir otro. */
  first: string;
  /** Cómo se llama no tener color, y cómo lo pide la API. */
  none: { name: string; code: string };
  /** Por color del tema del libro, sus tonos. */
  theme: string[][];
  disabled: boolean;
  onChoose: (code: string) => void;
}

/** Pone el último color elegido; la flecha abre los del tema, los estándar y cualquier otro. */
export function ColorButton({ name, icon, first, none, theme, disabled, onChoose }: Props) {
  const [last, setLast] = useState(first);

  const swatches = (colors: string[], close: () => void) =>
    colors.map((color, index) => (
      <button
        key={index}
        className="swatch"
        style={{ background: color }}
        title={color}
        aria-label={`${name}: ${color}`}
        onClick={() => {
          setLast(color);
          close();
          onChoose(colorCode(color));
        }}
      />
    ));

  return (
    <span className="split">
      <button
        className="tool"
        disabled={disabled}
        title={name}
        aria-label={name}
        onClick={() => onChoose(colorCode(last))}
      >
        <Icon name={icon} />
        <i className="ink" style={{ background: last }} />
      </button>
      <Menu
        name={`Elegir: ${name.toLowerCase()}`}
        className="chevron"
        disabled={disabled}
        face={<Icon name="chevron" />}
      >
        {(close) => (
          <>
            <button
              className="menu-item"
              onClick={() => {
                close();
                onChoose(none.code);
              }}
            >
              {none.name}
            </button>
            <p>Colores del tema</p>
            <div className="palette">
              {theme.map((shades, index) => (
                <div key={index}>{swatches(shades, close)}</div>
              ))}
            </div>
            <p>Colores estándar</p>
            <div className="palette">{swatches(STANDARD_COLORS, close)}</div>
            <label className="menu-item">
              Más colores…
              <input
                type="color"
                value={last}
                aria-label={`${name}: otro color`}
                onChange={(event) => {
                  setLast(event.target.value);
                  close();
                  onChoose(colorCode(event.target.value));
                }}
              />
            </label>
          </>
        )}
      </Menu>
    </span>
  );
}
