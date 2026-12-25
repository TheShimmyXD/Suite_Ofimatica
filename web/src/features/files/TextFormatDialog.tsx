import { useState } from "react";
import type { TextFormat } from "../../api/types";
import { FormDialog } from "../../shared/FormDialog";
import { DECIMALS, DELIMITERS, ENCODINGS, withCurrent } from "./textFormat";

interface Props {
  title: string;
  /** Qué pasa al aceptar. */
  note: string;
  format: TextFormat;
  onAccept: (format: TextFormat) => void;
  onClose: () => void;
}

const FIELDS = [
  { name: "delimiter", label: "Separador", choices: DELIMITERS },
  { name: "decimal", label: "Decimales", choices: DECIMALS },
  { name: "encoding", label: "Codificación", choices: ENCODINGS },
] as const;

/** Con qué está escrito un CSV, para leerlo o para guardarlo. */
export function TextFormatDialog({ title, note, format, onAccept, onClose }: Props) {
  const [now, setNow] = useState(format);
  return (
    <FormDialog title={title} canAccept onAccept={() => onAccept(now)} onClose={onClose}>
      <div className="text-format">
        {FIELDS.map(({ name, label, choices }, place) => (
          <label key={name}>
            {label}
            <select
              data-first={place === 0 || undefined}
              value={now[name]}
              onChange={({ target }) => setNow({ ...now, [name]: target.value })}
            >
              {withCurrent(choices, format[name]).map((choice) => (
                <option key={choice.value} value={choice.value}>
                  {choice.label}
                </option>
              ))}
            </select>
          </label>
        ))}
        <p>{note}</p>
      </div>
    </FormDialog>
  );
}
