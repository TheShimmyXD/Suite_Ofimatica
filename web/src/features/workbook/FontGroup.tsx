import { useState } from "react";
import { Icon, type IconName } from "../../shared/Icon";
import { IconButton } from "../../shared/IconButton";
import { Menu } from "../../shared/Menu";
import { ColorButton } from "./ColorButton";
import { FontSize } from "./FontSize";
import { BORDERS, FONTS, isOn, pressLetter, type Letter } from "./formatButtons";
import type { Formatting } from "./useFormatting";

const LETTERS: [Letter, string][] = [
  ["bold", "Negrita (Ctrl+N)"],
  ["italic", "Cursiva (Ctrl+K)"],
  ["underline", "Subrayado (Ctrl+4)"],
  ["strike", "Tachado"],
];

/** Letra, colores y bordes. */
export function FontGroup({ formatting }: { formatting: Formatting }) {
  const { style, choices, isReady, format } = formatting;
  const [border, setBorder] = useState(BORDERS[0]);
  const off = !isReady;
  const theme = choices?.colors ?? [];
  const chevron = <Icon name="chevron" />;
  const button = (icon: IconName, name: string, press: () => void, pressed?: boolean) => (
    <IconButton key={name} {...{ icon, name, press, pressed }} disabled={!isReady} />
  );

  return (
    <section>
      <div>
        <Menu
          name="Letra"
          className="field font"
          disabled={off}
          face={
            <>
              <span>{style?.family}</span>
              {chevron}
            </>
          }
        >
          {(close) =>
            FONTS.map((font) => (
              <button
                key={font}
                className="menu-item"
                style={{ fontFamily: `"${font}"` }}
                aria-pressed={font === style?.family}
                onClick={() => {
                  close();
                  format({ font });
                }}
              >
                {font}
              </button>
            ))
          }
        </Menu>
        <FontSize
          points={style?.points ?? null}
          disabled={off}
          onChoose={(size) => format({ size })}
        />
      </div>
      <div>
        {LETTERS.map(([letter, name]) =>
          button(
            letter,
            name,
            () => style && format(pressLetter(style, letter)),
            style && isOn(style, letter),
          ),
        )}
        <span className="separator" />
        <ColorButton
          name="Color de letra"
          icon="color"
          first="#ff0000"
          none={{ name: "Automático", code: "auto" }}
          theme={theme}
          disabled={off}
          onChoose={(color) => format({ color })}
        />
        <ColorButton
          name="Color de relleno"
          icon="fill"
          first="#ffff00"
          none={{ name: "Sin relleno", code: "none" }}
          theme={theme}
          disabled={off}
          onChoose={(fill) => format({ fill })}
        />
        <span className="split">
          {button(border.icon, border.name, () => format({ borders: border.change }))}
          <Menu name="Elegir los bordes" className="chevron" disabled={off} face={chevron}>
            {(close) =>
              BORDERS.map((choice) => (
                <button
                  key={choice.name}
                  className="menu-item"
                  onClick={() => {
                    close();
                    setBorder(choice);
                    format({ borders: choice.change });
                  }}
                >
                  <Icon name={choice.icon} />
                  {choice.name}
                </button>
              ))
            }
          </Menu>
        </span>
      </div>
      <h2>Letra</h2>
    </section>
  );
}
