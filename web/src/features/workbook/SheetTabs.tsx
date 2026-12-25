import { useEffect, useState, type CSSProperties } from "react";
import type { SheetTab } from "../../api/types";
import { ContextMenu, type MenuPlace } from "../../shared/ContextMenu";
import { PasswordDialog } from "../protection/PasswordDialog";
import { ColorChoices } from "./ColorChoices";
import { colorCode } from "./formatButtons";
import { SheetName } from "./SheetName";
import "./sheetTabs.css";
import { inkOver } from "./tabColor";
import type { SheetOrders } from "./useStructure";
import { useTabDrag } from "./useTabDrag";

interface Props {
  tabs: SheetTab[];
  /** Las que se pueden volver a mostrar. */
  hidden: SheetTab[];
  chosen: number | undefined;
  /** Los colores del tema del libro. */
  theme: string[][];
  onChoose: (index: number) => void;
  orders: SheetOrders;
  /** Devuelve el teclado a la hoja. */
  onLeave: () => void;
}

/** Lo que está abierto sobre una pestaña: su menú, o lo que él abre. */
interface Panel extends MenuPlace {
  tab: SheetTab;
  shows: "menu" | "color" | "hidden" | "password";
}

export function SheetTabs({ tabs, hidden, chosen, theme, onChoose, orders, onLeave }: Props) {
  const [panel, setPanel] = useState<Panel | null>(null);
  // La hoja cuyo nombre se está escribiendo.
  const [renamed, setRenamed] = useState<number | null>(null);
  const { strip, drag, hasDragged, handlers } = useTabDrag(
    (index, before) => void orders.move(index, before),
  );

  // Con muchas hojas, la que se muestra puede haber quedado fuera de la vista.
  useEffect(() => {
    strip.current
      ?.querySelector('[aria-selected="true"]')
      ?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [strip, chosen, tabs]);

  const close = () => setPanel(null);
  const last = tabs[tabs.length - 1]?.index;
  const markOf = (index: number) => {
    if (drag?.before === index) {
      return "before";
    }
    return drag && index === last && drag.before > last ? "after" : undefined;
  };

  return (
    <>
      <div
        ref={strip}
        className="tabs"
        role="tablist"
        aria-label="Hojas"
        onMouseDown={(event) => event.preventDefault()}
      >
        {tabs.map((tab) =>
          tab.index === renamed ? (
            <SheetName
              key={tab.index}
              name={tab.name}
              onAccept={async (name) => {
                const isAccepted = await orders.rename(tab.index, name);
                if (isAccepted) {
                  setRenamed(null);
                  onLeave();
                }
                return isAccepted;
              }}
              onCancel={() => {
                setRenamed(null);
                onLeave();
              }}
            />
          ) : (
            <button
              key={tab.index}
              role="tab"
              data-sheet={tab.index}
              data-drop={markOf(tab.index)}
              className={tab.color ? "colored" : undefined}
              style={tab.color ? colorsOf(tab.color) : undefined}
              aria-selected={tab.index === chosen}
              disabled={!tab.has_cells}
              title={tab.has_cells ? undefined : "Las hojas de gráfico todavía no se muestran"}
              {...handlers(tab.index)}
              onClick={() => {
                if (!hasDragged.current) {
                  onChoose(tab.index);
                }
              }}
              onDoubleClick={() => setRenamed(tab.index)}
              onContextMenu={(event) => {
                event.preventDefault();
                setPanel({ x: event.clientX, y: event.clientY, tab, shows: "menu" });
              }}
            >
              {tab.name}
            </button>
          ),
        )}
      </div>
      {panel?.shows === "menu" && (
        <ContextMenu
          key="menu"
          name={`Hoja ${panel.tab.name}`}
          place={panel}
          options={[
            { label: "Insertar hoja", pick: () => void orders.add(panel.tab.index) },
            {
              label: `Eliminar "${panel.tab.name}"`,
              pick: () => void orders.remove(panel.tab.index),
            },
            { label: "Cambiar nombre", pick: () => setRenamed(panel.tab.index) },
            { label: "Duplicar", pick: () => void orders.copy(panel.tab.index) },
            { label: "Color de pestaña...", pick: () => setPanel({ ...panel, shows: "color" }) },
            ...(panel.tab.lock === "open"
              ? [
                  {
                    label: "Desproteger hoja",
                    pick: () => void orders.unprotect(panel.tab.index),
                  },
                ]
              : []),
            ...(panel.tab.lock === "key"
              ? [
                  {
                    label: "Desproteger hoja...",
                    pick: () => setPanel({ ...panel, shows: "password" as const }),
                  },
                ]
              : []),
            { label: "Ocultar", pick: () => void orders.show(panel.tab.index, false) },
            ...(hidden.length > 0
              ? [
                  {
                    label: "Mostrar...",
                    pick: () => setPanel({ ...panel, shows: "hidden" as const }),
                  },
                ]
              : []),
          ]}
          onClose={close}
        />
      )}
      {panel?.shows === "hidden" && (
        <ContextMenu
          key="hidden"
          name="Mostrar una hoja oculta"
          place={panel}
          options={hidden.map((tab) => ({
            label: tab.name,
            pick: () => void orders.show(tab.index, true),
          }))}
          onClose={close}
        />
      )}
      {panel?.shows === "password" && (
        <PasswordDialog
          sheet={panel.tab.name}
          onTry={(password) => orders.unlock(panel.tab.index, password)}
          onClose={() => {
            close();
            onLeave();
          }}
        />
      )}
      {panel?.shows === "color" && (
        <ContextMenu
          key="color"
          name={`Color de la pestaña ${panel.tab.name}`}
          place={panel}
          options={[]}
          onClose={close}
        >
          <ColorChoices
            name="Color de pestaña"
            none="Sin color"
            theme={theme}
            value={panel.tab.color ?? "#ffffff"}
            onChoose={(color) => {
              close();
              void orders.paint(panel.tab.index, color && colorCode(color));
            }}
          />
        </ContextMenu>
      )}
    </>
  );
}

const colorsOf = (color: string) => ({ "--tab": color, "--ink": inkOver(color) }) as CSSProperties;
