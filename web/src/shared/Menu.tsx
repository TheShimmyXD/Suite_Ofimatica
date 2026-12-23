import { useEffect, useEffectEvent, useRef, useState, type ReactNode } from "react";

interface Props {
  /** Para qué es: lo que se lee al pasar el ratón. */
  name: string;
  /** Lo que muestra el botón que lo abre. */
  face: ReactNode;
  className?: string;
  disabled?: boolean;
  /** Lo de adentro. close lo cierra tras elegir. */
  children: (close: () => void) => ReactNode;
}

/** Un botón que despliega algo debajo. Se cierra al elegir, con un clic afuera o con una tecla. */
export function Menu({ name, face, className = "tool", disabled = false, children }: Props) {
  const [isOpen, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);

  const close = () => setOpen(false);
  const onPointer = useEffectEvent((event: PointerEvent) => {
    if (!box.current?.contains(event.target as Node)) {
      close();
    }
  });
  const onKey = useEffectEvent((event: KeyboardEvent) => {
    close();
    if (event.key === "Escape") {
      event.stopPropagation();
      event.preventDefault();
    }
  });
  useEffect(() => {
    if (!isOpen) {
      return;
    }
    // El selector de color del sistema se queda con el teclado: al cerrar vuelve a quien lo tenía.
    const [owner, menu] = [document.activeElement, box.current];
    const pointer = (event: PointerEvent) => onPointer(event);
    const key = (event: KeyboardEvent) => onKey(event);
    window.addEventListener("pointerdown", pointer, true);
    window.addEventListener("keydown", key, true);
    return () => {
      window.removeEventListener("pointerdown", pointer, true);
      window.removeEventListener("keydown", key, true);
      const now = document.activeElement;
      if (owner instanceof HTMLElement && (now === document.body || menu?.contains(now))) {
        owner.focus({ preventScroll: true });
      }
    };
  }, [isOpen]);

  return (
    <span className="menu" ref={box}>
      <button
        className={className}
        disabled={disabled}
        title={name}
        aria-label={name}
        aria-haspopup="true"
        aria-expanded={isOpen}
        onClick={() => setOpen(!isOpen)}
      >
        {face}
      </button>
      {isOpen && !disabled && (
        <div className="menu-panel" role="group" aria-label={`Opciones: ${name}`}>
          {children(close)}
        </div>
      )}
    </span>
  );
}
