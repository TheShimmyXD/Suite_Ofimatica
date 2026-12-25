import { Icon } from "../../shared/Icon";
import { IconButton } from "../../shared/IconButton";
import type { Finding } from "../finding/useFinding";
import type { Lists } from "./useLists";

interface Props {
  lists: Lists;
  finding: Finding;
  isReady: boolean;
}

/** Ordenar y filtrar la lista de la celda activa, y buscar en la hoja. */
export function DataGroup({ lists, finding, isReady }: Props) {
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
        <IconButton
          icon="find"
          name="Buscar y reemplazar (Ctrl+B)"
          press={() => void finding.open("find")}
          disabled={!isReady}
        />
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
