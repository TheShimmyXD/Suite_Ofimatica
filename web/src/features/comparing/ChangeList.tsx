import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import type { SheetPair } from "../../api/comparing";
import { changeText, formerPlace, KINDS, placeText, type Change } from "./changes";

interface Props {
  changes: Change[];
  pairs: SheetPair[];
  chosen: Change | null;
  onChoose: (change: Change) => void;
}

const ROW = 26;
// Lo que se pinta de más arriba y abajo: al desplazar no se ve vacío.
const SPARE = 8;
// Lo que se supone que mide la lista antes de poder medirla.
const FIRST_HEIGHT = 400;

/** Los cambios uno por uno. Pueden ser miles: solo se pintan los que se ven. */
export function ChangeList({ changes, pairs, chosen, onChoose }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [scroll, setScroll] = useState({ top: 0, height: FIRST_HEIGHT });
  const place = chosen === null ? -1 : changes.indexOf(chosen);

  const measure = () => {
    if (box.current !== null) {
      const { scrollTop: top, clientHeight } = box.current;
      setScroll({ top, height: clientHeight || FIRST_HEIGHT });
    }
  };
  useEffect(() => {
    const scroller = box.current;
    if (scroller === null) {
      return;
    }
    scroller.focus();
    const observer = new ResizeObserver(measure);
    observer.observe(scroller);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    const scroller = box.current;
    if (scroller !== null && place >= 0) {
      const least = (place + 1) * ROW - scroller.clientHeight;
      scroller.scrollTop = Math.min(place * ROW, Math.max(scroller.scrollTop, least));
    }
  }, [place]);

  const onKeyDown = (event: KeyboardEvent) => {
    const page = Math.max(Math.floor(scroll.height / ROW) - 1, 1);
    const last = changes.length - 1;
    const steps: Record<string, number> = {
      ArrowDown: place + 1,
      ArrowUp: place < 0 ? 0 : place - 1,
      PageDown: place + page,
      PageUp: place - page,
      Home: 0,
      End: last,
    };
    if (event.key in steps && changes.length > 0) {
      event.preventDefault();
      onChoose(changes[Math.min(Math.max(steps[event.key], 0), last)]);
    }
  };

  const first = Math.max(Math.floor(scroll.top / ROW) - SPARE, 0);
  const seen = changes.slice(first, Math.ceil((scroll.top + scroll.height) / ROW) + SPARE);
  return (
    <div className="change-list">
      <div className="change-row change-head" aria-hidden="true">
        <span>Hoja</span>
        <span>Celda</span>
        <span>Cambio</span>
        <span>Antes</span>
        <span>Ahora</span>
      </div>
      <div
        className="change-box"
        ref={box}
        role="listbox"
        aria-label="Cambios"
        aria-activedescendant={place < 0 ? undefined : `change-${place}`}
        tabIndex={0}
        onScroll={measure}
        onKeyDown={onKeyDown}
      >
        <div style={{ height: changes.length * ROW, paddingTop: first * ROW }}>
          {seen.map((change, step) => (
            <ChangeRow
              key={first + step}
              id={`change-${first + step}`}
              change={change}
              sheet={pairs[change.pair].name}
              isChosen={change === chosen}
              onChoose={() => onChoose(change)}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

interface RowProps {
  id: string;
  change: Change;
  sheet: string;
  isChosen: boolean;
  onChoose: () => void;
}

function ChangeRow({ id, change, sheet, isChosen, onChoose }: RowProps) {
  const former = formerPlace(change);
  return (
    <div className="change-row" id={id} role="option" aria-selected={isChosen} onClick={onChoose}>
      <span>{sheet}</span>
      <span>
        {placeText(change)}
        {former !== null && <small> (antes {former})</small>}
      </span>
      <span>
        <i className="swatch" style={{ background: KINDS[change.kind].color }} />
        {changeText(change)}
      </span>
      <span title={change.before}>{change.before}</span>
      <span title={change.after}>{change.after}</span>
    </div>
  );
}
