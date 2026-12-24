import { AlignGroup } from "./AlignGroup";
import { FontGroup } from "./FontGroup";
import { ClipboardGroup } from "../clipboard/ClipboardGroup";
import type { Clipboard } from "../clipboard/useClipboard";
import "./FormatRibbon.css";
import { NumberGroup } from "./NumberGroup";
import type { Formatting } from "./useFormatting";

interface Props {
  formatting: Formatting;
  clipboard: Clipboard;
}

/** Los botones, en grupos. En verde, lo que ya tiene la celda activa. */
export function FormatRibbon({ formatting, clipboard }: Props) {
  return (
    // Un clic en un botón no le quita el teclado a la hoja.
    <div
      className="ribbon"
      role="toolbar"
      aria-label="Formato"
      onMouseDown={(event) => event.preventDefault()}
    >
      <ClipboardGroup clipboard={clipboard} isReady={formatting.isReady} />
      <FontGroup formatting={formatting} />
      <AlignGroup formatting={formatting} />
      <NumberGroup formatting={formatting} />
    </div>
  );
}
