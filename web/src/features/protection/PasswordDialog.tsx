import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import "../validation/validation.css";
import "./protection.css";

interface Props {
  /** El nombre de la hoja. */
  sheet: string;
  /** Dice por qué no se pudo; null si se quitó. */
  onTry: (password: string) => Promise<string | null>;
  onClose: () => void;
}

/** Pide la clave de una hoja protegida. Si no es esa, lo dice y deja corregirla. */
export function PasswordDialog({ sheet, onTry, onClose }: Props) {
  const field = useRef<HTMLInputElement>(null);
  const [why, setWhy] = useState<string | null>(null);

  useEffect(() => field.current?.focus(), []);

  const attempt = async () => {
    const found = await onTry(field.current?.value ?? "");
    if (found === null) {
      onClose();
      return;
    }
    setWhy(found);
    field.current?.select();
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    void attempt();
  };
  const onKeyDown = (event: KeyboardEvent) => {
    // Ninguna tecla llega a la hoja ni a los atajos.
    event.stopPropagation();
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
    } else if (event.key === "Enter" && event.target === field.current) {
      // La tecla que cierra el cuadro no debe llegar a la celda, que recibe el teclado.
      event.preventDefault();
      void attempt();
    }
  };

  return (
    <div className="alert-veil">
      <form
        className="alert-box password-box"
        role="dialog"
        aria-modal="true"
        aria-label={`Desproteger la hoja ${sheet}`}
        onSubmit={onSubmit}
        onKeyDown={onKeyDown}
      >
        <h2>Desproteger &quot;{sheet}&quot;</h2>
        <label>
          Contraseña
          <input ref={field} type="password" autoComplete="off" aria-invalid={why !== null} />
        </label>
        {why !== null && (
          <p className="password-error" role="alert">
            {why}
          </p>
        )}
        <div className="alert-buttons">
          <button type="submit">Aceptar</button>
          <button type="button" onClick={onClose}>
            Cancelar
          </button>
        </div>
      </form>
    </div>
  );
}
