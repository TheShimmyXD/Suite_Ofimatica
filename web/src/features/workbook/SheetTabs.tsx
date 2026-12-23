import { useState } from "react";
import type { SheetTab } from "../../api/types";
import { ContextMenu, type MenuPlace } from "../../shared/ContextMenu";

interface Props {
  tabs: SheetTab[];
  chosen: number | undefined;
  onChoose: (index: number) => void;
  /** Pone una hoja antes de esa. */
  onAdd: (index: number) => void;
  onRemove: (index: number) => void;
}

export function SheetTabs({ tabs, chosen, onChoose, onAdd, onRemove }: Props) {
  const [menu, setMenu] = useState<(MenuPlace & { tab: SheetTab }) | null>(null);
  return (
    <>
      <div
        className="tabs"
        role="tablist"
        aria-label="Hojas"
        onMouseDown={(event) => event.preventDefault()}
      >
        {tabs.map((tab) => (
          <button
            key={tab.index}
            role="tab"
            aria-selected={tab.index === chosen}
            disabled={!tab.has_cells}
            title={tab.has_cells ? undefined : "Las hojas de gráfico todavía no se muestran"}
            onClick={() => onChoose(tab.index)}
            onContextMenu={(event) => {
              event.preventDefault();
              setMenu({ x: event.clientX, y: event.clientY, tab });
            }}
          >
            {tab.name}
          </button>
        ))}
      </div>
      {menu && (
        <ContextMenu
          name={`Hoja ${menu.tab.name}`}
          place={menu}
          options={[
            { label: "Insertar hoja", pick: () => onAdd(menu.tab.index) },
            { label: `Eliminar «${menu.tab.name}»`, pick: () => onRemove(menu.tab.index) },
          ]}
          onClose={() => setMenu(null)}
        />
      )}
    </>
  );
}
