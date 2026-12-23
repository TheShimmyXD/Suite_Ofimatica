import { AlignGroup } from "./AlignGroup";
import { FontGroup } from "./FontGroup";
import "./FormatRibbon.css";
import { NumberGroup } from "./NumberGroup";
import type { Formatting } from "./useFormatting";

/** Los botones de formato, en grupos. En verde, lo que ya tiene la celda activa. */
export function FormatRibbon({ formatting }: { formatting: Formatting }) {
  return (
    // Un clic en un botón no le quita el teclado a la hoja.
    <div
      className="ribbon"
      role="toolbar"
      aria-label="Formato"
      onMouseDown={(event) => event.preventDefault()}
    >
      <FontGroup formatting={formatting} />
      <AlignGroup formatting={formatting} />
      <NumberGroup formatting={formatting} />
    </div>
  );
}
