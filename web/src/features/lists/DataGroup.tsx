import { Icon } from "../../shared/Icon";
import { IconButton } from "../../shared/IconButton";
import type { Lists } from "./useLists";

/** Ordenar y filtrar la lista de la celda activa. */
export function DataGroup({ lists, isReady }: { lists: Lists; isReady: boolean }) {
  const { own, sortCell, askSort, toggleFilter, clear, reapply } = lists;
  const isFiltering = own !== null && own.filtering.length > 0;
  return (
    <section>
      <div>
        <IconButton
          icon="sortUp"
          name="Ordenar de A a Z"
          press={() => sortCell(false)}
          disabled={!isReady}
        />
        <button
          className="tool"
          disabled={!isReady}
          title="Ordenar por varias columnas"
          onClick={() => void askSort()}
        >
          <Icon name="sort" />
          Ordenar
        </button>
      </div>
      <div>
        <IconButton
          icon="sortDown"
          name="Ordenar de Z a A"
          press={() => sortCell(true)}
          disabled={!isReady}
        />
        <button
          className="tool"
          disabled={!isReady}
          aria-pressed={own !== null}
          title="Poner o quitar las flechas de filtro"
          onClick={toggleFilter}
        >
          <Icon name="filter" />
          Filtro
        </button>
        <IconButton
          icon="clearFilter"
          name="Borrar lo que filtra"
          press={clear}
          disabled={!isReady || !isFiltering}
        />
        <IconButton
          icon="reapply"
          name="Volver a aplicar el filtro"
          press={reapply}
          disabled={!isReady || !isFiltering}
        />
      </div>
      <h2>Datos</h2>
    </section>
  );
}
