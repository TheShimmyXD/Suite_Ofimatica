import { Icon } from "../../shared/Icon";
import { IconButton } from "../../shared/IconButton";
import { Menu } from "../../shared/Menu";
import { specialOptions } from "./clipboardMenu";
import type { Clipboard } from "./useClipboard";

/** Pegar, cortar, copiar y copiar formato. */
export function ClipboardGroup({ clipboard, isReady }: { clipboard: Clipboard; isReady: boolean }) {
  const { askPaste, cut, copy, brush, startBrush } = clipboard;
  const special = specialOptions(clipboard);
  return (
    <section>
      <div>
        <span className="split">
          <button className="tool" disabled={!isReady} title="Pegar (Ctrl+V)" onClick={askPaste}>
            <Icon name="paste" />
            Pegar
          </button>
          <Menu
            name="Pegado especial"
            className="chevron"
            disabled={!isReady || special.length === 0}
            face={<Icon name="chevron" />}
          >
            {(close) =>
              special.map(({ label, pick }) => (
                <button
                  key={label}
                  className="menu-item"
                  onClick={() => {
                    close();
                    pick();
                  }}
                >
                  {label}
                </button>
              ))
            }
          </Menu>
        </span>
      </div>
      <div>
        <IconButton icon="cut" name="Cortar (Ctrl+X)" press={cut} disabled={!isReady} />
        <IconButton icon="copy" name="Copiar (Ctrl+C)" press={copy} disabled={!isReady} />
        <IconButton
          icon="brush"
          name="Copiar formato. Doble clic: varias veces"
          press={() => startBrush(false)}
          pressTwice={() => startBrush(true)}
          pressed={brush !== null}
          disabled={!isReady}
        />
      </div>
      <h2>Portapapeles</h2>
    </section>
  );
}
