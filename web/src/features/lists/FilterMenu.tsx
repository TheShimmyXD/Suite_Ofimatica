import {
  useEffect,
  useEffectEvent,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import type { ColumnView, FilterRule } from "../../api/lists";
import { Icon } from "../../shared/Icon";
import { menuPlace, sidePlace } from "./arrowPlaces";
import { NAMES, optionsOf, type Option, type Pick } from "./filterOptions";
import { useValueList } from "./useValueList";
import { ValueTree } from "./ValueTree";

interface Props {
  view: ColumnView;
  heading: string;
  /** Dónde está su flecha en la ventana; null si no se ve. */
  arrowNow: () => DOMRect | null;
  onSort: (descends: boolean) => void;
  onFilter: (rule: FilterRule) => void;
  /** Una opción que antes pregunta algo. */
  onAsk: (pick: Pick) => void;
  onClose: () => void;
}

const roomNow = () => ({ width: window.innerWidth, height: window.innerHeight });

function put(menu: HTMLElement | null, place: { left: number; top: number }): void {
  if (menu !== null) {
    menu.style.left = `${place.left}px`;
    menu.style.top = `${place.top}px`;
  }
}

/** Lo que se despliega de la flecha de un filtro: ordenar, condiciones y la lista de valores. */
export function FilterMenu({ view, heading, arrowNow, ...orders }: Props) {
  const { onSort, onFilter, onAsk, onClose } = orders;
  const { values, is_filtering: isFiltering, rule } = view;
  const box = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const branch = useRef<HTMLButtonElement>(null);
  const [showsMore, setShowsMore] = useState(false);
  const list = useValueList(values);
  const names = NAMES[values.kind];
  const offersAdding = list.search !== "" && list.count > 0;

  useLayoutEffect(() => {
    const arrow = arrowNow();
    if (box.current !== null && arrow !== null) {
      put(box.current, menuPlace(arrow, box.current.getBoundingClientRect(), roomNow()));
    }
    // Se pone una vez: mientras está abierto, la hoja no se mueve.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onOutside = useEffectEvent((event: Event) => {
    const { target } = event;
    // El clic en una flecha ya lo cierra, y abre el de la otra. Al cambiar de tamaño es window.
    const isOurs =
      target instanceof Element &&
      (box.current?.contains(target) || target.closest(".filter-arrow") !== null);
    if (!isOurs) {
      onClose();
    }
  });
  useEffect(() => {
    // Al cerrar, el teclado vuelve a quien lo tenía.
    const [owner, menu] = [document.activeElement, box.current];
    field.current?.focus({ preventScroll: true });
    const outside = (event: Event) => onOutside(event);
    const events = ["pointerdown", "wheel", "resize"];
    events.forEach((name) => window.addEventListener(name, outside, true));
    return () => {
      events.forEach((name) => window.removeEventListener(name, outside, true));
      const now = document.activeElement;
      if (owner instanceof HTMLElement && (now === document.body || menu?.contains(now))) {
        owner.focus({ preventScroll: true });
      }
    };
  }, []);

  const accept = () => {
    if (!list.canAccept) {
      return;
    }
    const next = list.rule();
    // Todo marcado y sin filtro: no hay nada que cambiar.
    if (Object.keys(next).length === 0 && !isFiltering) {
      onClose();
    } else {
      onFilter(next);
    }
  };

  const leaveMore = () => {
    setShowsMore(false);
    branch.current?.focus();
  };
  const choose = ({ pick }: Option) => {
    if ("rule" in pick) {
      onFilter(pick.rule);
    } else {
      onAsk(pick);
    }
  };

  /** Pasa el teclado a otra parte del menú, en círculo. */
  const step = (by: number) => {
    const inner = box.current?.querySelector('[role="menu"]');
    const all = (inner ?? box.current)!.querySelectorAll<HTMLElement>(
      'button:enabled, input, [role="tree"]',
    );
    const parts = [...all];
    const now = parts.indexOf(document.activeElement as HTMLElement);
    parts[(now + by + parts.length) % parts.length]?.focus();
  };
  const onKeyDown = (event: KeyboardEvent) => {
    // Las teclas son del menú: ninguna llega a la hoja ni a los atajos.
    event.stopPropagation();
    const { key, shiftKey, target } = event;
    const isButton = target instanceof HTMLButtonElement;
    if (key === "Escape") {
      if (showsMore) {
        leaveMore();
      } else {
        onClose();
      }
    } else if (key === "ArrowDown" || key === "ArrowUp" || key === "Tab") {
      step(key === "ArrowUp" || (key === "Tab" && shiftKey) ? -1 : 1);
    } else if (key === "ArrowRight" && target === branch.current) {
      setShowsMore(true);
    } else if (key === "ArrowLeft" && showsMore) {
      leaveMore();
    } else if (key === "Enter" && !isButton) {
      accept();
    } else {
      return;
    }
    event.preventDefault();
  };

  return (
    <div
      className="filter-menu"
      role="dialog"
      aria-label={`Filtro de ${heading}`}
      ref={box}
      onKeyDown={onKeyDown}
      onContextMenu={(event) => event.preventDefault()}
    >
      <button className="menu-item" onClick={() => onSort(false)}>
        <Icon name="sortUp" />
        {names.up}
      </button>
      <button className="menu-item" onClick={() => onSort(true)}>
        <Icon name="sortDown" />
        {names.down}
      </button>
      <hr />
      <button className="menu-item" disabled={!isFiltering} onClick={() => onFilter({})}>
        <Icon name="clearFilter" />
        <span className="filter-heading">Borrar filtro de &quot;{heading}&quot;</span>
      </button>
      <button
        className="menu-item"
        ref={branch}
        aria-haspopup="menu"
        aria-expanded={showsMore}
        onClick={() => setShowsMore(!showsMore)}
      >
        {/* El hueco de los iconos: los textos van alineados. */}
        <span className="icon">{rule && !rule.other && <Icon name="check" />}</span>
        {names.filters}
        <span className="filter-more" />
      </button>
      {showsMore && (
        <MoreFilters
          name={names.filters}
          options={optionsOf(values.kind, rule)}
          lineNow={() => branch.current?.getBoundingClientRect() ?? null}
          onChoose={choose}
        />
      )}
      <hr />
      <input
        className="filter-search"
        type="text"
        aria-label="Buscar"
        placeholder="Buscar"
        spellCheck={false}
        ref={field}
        value={list.search}
        onChange={({ target }) => list.seek(target.value)}
        onFocus={() => setShowsMore(false)}
      />
      {/* Al buscar se empieza otra vez por arriba. "Agregar" ocupa un renglón de la lista: si el
          menú creciera, los botones podrían salirse de la ventana. */}
      <ValueTree key={list.search} list={list} page={offersAdding ? 8 : 9} />
      {offersAdding && (
        <label className="filter-adds">
          <input
            type="checkbox"
            checked={list.adds}
            onChange={({ target }) => list.setAdds(target.checked)}
          />
          Agregar la selección actual al filtro
        </label>
      )}
      {values.is_cut && <p className="filter-note">No se muestran todos los valores.</p>}
      <div className="alert-buttons">
        <button className="accept" disabled={!list.canAccept} onClick={accept}>
          Aceptar
        </button>
        <button onClick={onClose}>Cancelar</button>
      </div>
    </div>
  );
}

interface MoreProps {
  name: string;
  options: Option[];
  /** Dónde está el renglón que las despliega. */
  lineNow: () => DOMRect | null;
  onChoose: (option: Option) => void;
}

function MoreFilters({ name, options, lineNow, onChoose }: MoreProps) {
  const box = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const line = lineNow();
    if (box.current !== null && line !== null) {
      put(box.current, sidePlace(line, box.current.getBoundingClientRect(), roomNow()));
      box.current.querySelector("button")?.focus();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return (
    <div className="filter-menu more" role="menu" aria-label={name} ref={box}>
      {options.map((option) => (
        <button
          key={option.label}
          className={option.isApart ? "menu-item apart" : "menu-item"}
          role="menuitem"
          onClick={() => onChoose(option)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
