import { useState } from "react";
import { Icon, type IconName } from "../../shared/Icon";
import { Menu } from "../../shared/Menu";
import { ColorChoices } from "./ColorChoices";
import { colorCode } from "./formatButtons";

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

/** Pone el último color elegido; la flecha abre los demás. */
export function ColorButton({ name, icon, first, none, theme, disabled, onChoose }: Props) {
  const [last, setLast] = useState(first);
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
          <ColorChoices
            name={name}
            none={none.name}
            theme={theme}
            value={last}
            onChoose={(color) => {
              if (color !== null) {
                setLast(color);
              }
              close();
              onChoose(color === null ? none.code : colorCode(color));
            }}
          />
        )}
      </Menu>
    </span>
  );
}
