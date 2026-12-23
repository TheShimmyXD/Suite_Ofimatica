import { Icon, type IconName } from "../../shared/Icon";
import { IconButton } from "../../shared/IconButton";
import { Menu } from "../../shared/Menu";
import type { Formatting } from "./useFormatting";

const NUMBERS: [string, string, string][] = [
  ["accounting", "$", "Formato de contabilidad"],
  ["percent", "%", "Porcentaje"],
  ["comma", "000", "Millares"],
];

/** El formato de número y sus decimales. */
export function NumberGroup({ formatting }: { formatting: Formatting }) {
  const { style, choices, isReady, format, changeDecimals } = formatting;
  const off = !isReady;
  const numbers = choices?.numbers ?? [];
  const chevron = <Icon name="chevron" />;
  const button = (icon: IconName, name: string, press: () => void, pressed?: boolean) => (
    <IconButton key={name} {...{ icon, name, press, pressed }} disabled={!isReady} />
  );

  return (
    <section>
      <div>
        <Menu
          name="Formato de número"
          className="field number"
          disabled={off}
          face={
            <>
              <span>{style?.number_format}</span>
              {chevron}
            </>
          }
        >
          {(close) =>
            numbers.map(({ name, code }) => (
              <button
                key={name}
                className="menu-item"
                aria-pressed={name === style?.number_format}
                onClick={() => {
                  close();
                  format({ number_format: code });
                }}
              >
                {name}
              </button>
            ))
          }
        </Menu>
      </div>
      <div>
        {NUMBERS.map(([key, face, name]) => (
          <button
            key={key}
            className="tool"
            disabled={off}
            title={name}
            aria-label={name}
            onClick={() => {
              const choice = numbers.find((one) => one.key === key);
              if (choice) {
                format({ number_format: choice.code });
              }
            }}
          >
            <b>{face}</b>
          </button>
        ))}
        <span className="separator" />
        {button("decimalsMore", "Aumentar decimales", () => changeDecimals(1))}
        {button("decimalsLess", "Disminuir decimales", () => changeDecimals(-1))}
      </div>
      <h2>Número</h2>
    </section>
  );
}
