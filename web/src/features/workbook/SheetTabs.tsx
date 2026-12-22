import type { SheetTab } from "../../api/types";

interface Props {
  tabs: SheetTab[];
  chosen: number | undefined;
  onChoose: (index: number) => void;
}

export function SheetTabs({ tabs, chosen, onChoose }: Props) {
  return (
    <footer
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
        >
          {tab.name}
        </button>
      ))}
    </footer>
  );
}
