import { useEffect, useRef, type CSSProperties, type RefObject } from "react";
import type { LinkView, NoteView } from "../../api/types";
import { NOTE_PADDING, noteText, type Place } from "./notes";

const FAMILY = "Tahoma, Verdana, sans-serif";

const boxStyle = (place: Place, fill: string, scale: number): CSSProperties => ({
  ...place,
  background: fill,
  padding: NOTE_PADDING * scale,
});

interface CardProps {
  note: NoteView;
  place: Place;
  scale: number;
}

/** Una nota como se ve al pasar el ratón por su celda. */
export function NoteCard({ note, place, scale }: CardProps) {
  return (
    <div className="note" role="note" style={boxStyle(place, note.fill, scale)}>
      {note.runs.map((run, i) => (
        <span
          key={i}
          style={{
            fontFamily: `"${run.family}", ${FAMILY}`,
            fontSize: run.size * scale,
            fontWeight: run.bold ? "bold" : "normal",
            fontStyle: run.italic ? "italic" : "normal",
            textDecoration:
              [run.underline !== null && "underline", run.strike && "line-through"]
                .filter(Boolean)
                .join(" ") || "none",
            color: run.color ?? undefined,
          }}
        >
          {run.text}
        </span>
      ))}
    </div>
  );
}

interface EditorProps {
  /** null si la celda no tiene: empieza con el nombre de quien la escribe. */
  note: NoteView | null;
  author: string;
  place: Place;
  scale: number;
  field: RefObject<HTMLTextAreaElement | null>;
  onDone: (text: string) => void;
}

/** Donde se escribe una nota. Como en Excel, salir de ella la deja escrita: también con Escape. */
export function NoteEditor({ note, author, place, scale, field, onDone }: EditorProps) {
  const isDone = useRef(false);
  const start = note === null ? (author ? `${author}:\n` : "") : noteText(note);

  useEffect(() => {
    field.current?.focus({ preventScroll: true });
    field.current?.setSelectionRange(start.length, start.length);
    // Solo al abrirse: después el cursor es de quien escribe.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const finish = (text: string) => {
    if (!isDone.current) {
      isDone.current = true;
      onDone(text);
    }
  };

  return (
    <textarea
      className="note note-editor"
      ref={field}
      aria-label="Nota"
      spellCheck={false}
      defaultValue={start}
      style={{
        ...boxStyle(place, note?.fill ?? "#ffffe1", scale),
        fontFamily: FAMILY,
        fontSize: 12 * scale,
      }}
      onBlur={(event) => finish(event.target.value)}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          finish(event.currentTarget.value);
        } else if (event.ctrlKey && event.key.toLowerCase() === "s") {
          // Guardar incluye la nota que se escribe.
          finish(event.currentTarget.value);
          return;
        }
        // Lo demás es de la nota: Ctrl+Z no deshace en la hoja.
        event.stopPropagation();
      }}
    />
  );
}

/** A dónde va un enlace, al pasar el ratón por su celda. */
export function LinkTip({ link, place }: { link: LinkView; place: Place }) {
  return (
    <div className="link-tip" role="tooltip" style={{ left: place.left, top: place.top }}>
      <p>{link.tip || link.address}</p>
      {link.tip && <p className="link-address">{link.address}</p>}
      <p className="link-hint">
        {link.kind === "place" ? "Ctrl+clic para ir allá" : "Ctrl+clic para abrirlo"}
      </p>
    </div>
  );
}
