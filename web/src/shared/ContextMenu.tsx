import { useEffect, useEffectEvent, useLayoutEffect, useRef, type ReactNode } from "react";

/** Dónde se hizo clic, en la pantalla. */
export interface MenuPlace {
  x: number;
  y: number;
}

interface Props {
  name: string;
  place: MenuPlace;
  options: { label: string; pick: () => void }[];
  onClose: () => void;
  /** Lo que va debajo de las opciones. */
  children?: ReactNode;
}

// Lo que separa el menú del borde de la ventana.
const GAP = 4;

/** El menú del clic derecho. Se cierra al elegir, con un clic afuera, con la rueda o con Escape. */
export function ContextMenu({ name, place, options, onClose, children }: Props) {
  const box = useRef<HTMLDivElement>(null);
  // Quien tenía el teclado al abrirlo.
  const owner = useRef<HTMLElement | null>(null);
  const { x, y } = place;

  // Cerca de un borde se corre hasta caber entero.
  useLayoutEffect(() => {
    const menu = box.current;
    if (menu !== null) {
      const { width, height } = menu.getBoundingClientRect();
      menu.style.left = `${Math.max(Math.min(x, window.innerWidth - width - GAP), 0)}px`;
      menu.style.top = `${Math.max(Math.min(y, window.innerHeight - height - GAP), 0)}px`;
    }
  }, [x, y]);

  const onOutside = useEffectEvent((event: Event) => {
    if (!box.current?.contains(event.target as Node)) {
      onClose();
    }
  });
  const onKey = useEffectEvent((event: KeyboardEvent) => {
    const items = [...(box.current?.querySelectorAll("button") ?? [])];
    const now = items.indexOf(document.activeElement as HTMLButtonElement);
    const isPick = now >= 0 && (event.key === "Enter" || event.key === " ");
    // Las teclas son del menú: ninguna llega a la hoja.
    event.stopPropagation();
    if (isPick) {
      return;
    }
    event.preventDefault();
    if (event.key === "ArrowDown") {
      items[(now + 1) % items.length]?.focus();
    } else if (event.key === "ArrowUp") {
      items[now <= 0 ? items.length - 1 : now - 1]?.focus();
    } else if (event.key === "Escape") {
      onClose();
    }
  });
  useEffect(() => {
    // Al cerrar, el teclado vuelve a quien lo tenía.
    const [before, menu] = [document.activeElement, box.current];
    owner.current = before instanceof HTMLElement ? before : null;
    const outside = (event: Event) => onOutside(event);
    const key = (event: KeyboardEvent) => onKey(event);
    window.addEventListener("pointerdown", outside, true);
    window.addEventListener("wheel", outside, true);
    window.addEventListener("keydown", key, true);
    return () => {
      window.removeEventListener("pointerdown", outside, true);
      window.removeEventListener("wheel", outside, true);
      window.removeEventListener("keydown", key, true);
      const now = document.activeElement;
      if (before instanceof HTMLElement && (now === document.body || menu?.contains(now))) {
        before.focus({ preventScroll: true });
      }
    };
  }, []);

  return (
    <div
      className="context-menu"
      ref={box}
      role="menu"
      aria-label={name}
      style={{ left: x, top: y }}
      onContextMenu={(event) => event.preventDefault()}
    >
      {options.map(({ label, pick }) => (
        <button
          key={label}
          className="menu-item"
          role="menuitem"
          onClick={() => {
            // Antes de la orden: un pegado le llega a quien tenga el teclado.
            owner.current?.focus({ preventScroll: true });
            onClose();
            pick();
          }}
        >
          {label}
        </button>
      ))}
      {children}
    </div>
  );
}
