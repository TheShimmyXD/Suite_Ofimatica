import type { MergeKind } from "../../api/types";
import { Icon, type IconName } from "../../shared/Icon";
import { IconButton } from "../../shared/IconButton";
import { Menu } from "../../shared/Menu";
import { downOf, pressAcross, pressDown, pressWrap, type Across, type Down } from "./formatButtons";
import type { Formatting } from "./useFormatting";

const DOWN: [Down, IconName, string][] = [
  ["top", "alignTop", "Alinear arriba"],
  ["center", "alignMiddle", "Alinear en el medio"],
  ["bottom", "alignBottom", "Alinear abajo"],
];
const ACROSS: [Across, IconName, string][] = [
  ["left", "alignLeft", "Alinear a la izquierda"],
  ["center", "alignCenter", "Centrar"],
  ["right", "alignRight", "Alinear a la derecha"],
];
const MERGES: [MergeKind, string][] = [
  ["center", "Combinar y centrar"],
  ["across", "Combinar horizontalmente"],
  ["merge", "Combinar celdas"],
  ["split", "Separar celdas"],
];

/** Dónde va el texto en su celda, y combinar. */
export function AlignGroup({ formatting }: { formatting: Formatting }) {
  const { style, isReady, format, merge } = formatting;
  const off = !isReady;
  const chevron = <Icon name="chevron" />;
  const button = (icon: IconName, name: string, press: () => void, pressed?: boolean) => (
    <IconButton key={name} {...{ icon, name, press, pressed }} disabled={!isReady} />
  );

  return (
    <section>
      <div>
        {DOWN.map(([side, icon, name]) =>
          button(
            icon,
            name,
            () => style && format(pressDown(style, side)),
            style && downOf(style) === side,
          ),
        )}
        <span className="separator" />
        <button
          className="tool"
          disabled={off}
          aria-pressed={style?.wrap}
          onClick={() => style && format(pressWrap(style))}
        >
          <Icon name="wrap" />
          Ajustar texto
        </button>
      </div>
      <div>
        {ACROSS.map(([side, icon, name]) =>
          button(
            icon,
            name,
            () => style && format(pressAcross(style, side)),
            style?.horizontal === side,
          ),
        )}
        <span className="separator" />
        {button("indentLess", "Disminuir sangría", () => format({ indent: -1 }))}
        {button("indentMore", "Aumentar sangría", () => format({ indent: 1 }))}
        <span className="separator" />
        <span className="split">
          <button
            className="tool"
            disabled={off}
            title="Combinar y centrar"
            onClick={() => merge("center")}
          >
            <Icon name="merge" />
            Combinar
          </button>
          <Menu name="Elegir cómo combinar" className="chevron" disabled={off} face={chevron}>
            {(close) =>
              MERGES.map(([kind, name]) => (
                <button
                  key={kind}
                  className="menu-item"
                  onClick={() => {
                    close();
                    merge(kind);
                  }}
                >
                  {name}
                </button>
              ))
            }
          </Menu>
        </span>
      </div>
      <h2>Alineación</h2>
    </section>
  );
}
