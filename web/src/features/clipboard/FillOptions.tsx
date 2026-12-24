import type { FillKind } from "../../api/types";
import { Icon } from "../../shared/Icon";
import { Menu } from "../../shared/Menu";
import type { Filled } from "./useClipboard";

const KINDS: [FillKind, string][] = [
  ["copy", "Copiar celdas"],
  ["series", "Serie de relleno"],
  ["formats", "Rellenar formatos solo"],
  ["no_formats", "Rellenar sin formato"],
];

interface Props {
  filled: Filled;
  /** La esquina de lo rellenado, en píxeles de la hoja. */
  place: { left: number; top: number };
  onChoose: (kind: FillKind) => void;
}

/** El botón que queda junto a lo rellenado, para cambiar cómo se rellenó. */
export function FillOptions({ filled, place, onChoose }: Props) {
  return (
    // Lo que se hace aquí no es un clic en la hoja.
    <div
      className="fill-options"
      style={place}
      onPointerDown={(event) => event.stopPropagation()}
      onDoubleClick={(event) => event.stopPropagation()}
    >
      <Menu name="Opciones de autorrelleno" face={<Icon name="fillDown" />}>
        {(close) =>
          KINDS.map(([kind, name]) => (
            <button
              key={kind}
              className="menu-item"
              aria-pressed={filled.kind === kind}
              onClick={() => {
                close();
                onChoose(kind);
              }}
            >
              {name}
            </button>
          ))
        }
      </Menu>
    </div>
  );
}
