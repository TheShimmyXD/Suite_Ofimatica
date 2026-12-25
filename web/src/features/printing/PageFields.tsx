import { useState } from "react";
import type { PageSettings } from "../../api/printing";
import { MarginsDialog, ScaleDialog } from "./PageDialogs";
import {
  ASK,
  CUSTOM,
  MARGINS,
  marginsId,
  papersWith,
  SCALES,
  scalingId,
  scalingText,
  type Choice,
} from "./pageChoices";

interface FieldProps {
  label: string;
  chosen: string;
  choices: Pick<Choice<unknown>, "id" | "label">[];
  onChoose: (id: string) => void;
}

function Field({ label, chosen, choices, onChoose }: FieldProps) {
  return (
    <label>
      {label}
      <select value={chosen} onChange={({ target }) => onChoose(target.value)}>
        {choices.map(({ id, label: text }) => (
          <option key={id} value={id}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

interface Props {
  settings: PageSettings;
  onChange: (settings: PageSettings) => void;
}

/** Orientación, papel, márgenes y escala de la hoja: se guardan con el libro. */
export function PageFields({ settings, onChange }: Props) {
  const [asks, setAsks] = useState<"margins" | "scale" | null>(null);
  const papers = papersWith(settings.paper);
  const margins = marginsId(settings.margins);
  const scaling = scalingId(settings);
  const close = () => setAsks(null);
  const change = (part: Partial<PageSettings>) => {
    close();
    onChange({ ...settings, ...part });
  };
  /** Lo del menú, más lo que tiene la hoja si es otra cosa, más escribirlo a mano. */
  const offered = (choices: FieldProps["choices"], chosen: string, now: string, ask: string) => [
    ...choices,
    ...(chosen === CUSTOM ? [{ id: CUSTOM, label: now }] : []),
    { id: ASK, label: ask },
  ];
  return (
    <>
      <Field
        label="Orientación"
        chosen={settings.is_landscape ? "landscape" : "portrait"}
        choices={[
          { id: "portrait", label: "Vertical" },
          { id: "landscape", label: "Horizontal" },
        ]}
        onChoose={(id) => change({ is_landscape: id === "landscape" })}
      />
      <Field
        label="Papel"
        chosen={String(settings.paper)}
        choices={papers}
        onChoose={(id) => change({ paper: Number(id) })}
      />
      <Field
        label="Márgenes"
        chosen={margins}
        choices={offered(MARGINS, margins, "Personalizados", "Personalizar...")}
        onChoose={(id) => {
          const found = MARGINS.find((choice) => choice.id === id);
          if (found) {
            change({ margins: found.value });
          } else if (id === ASK) {
            setAsks("margins");
          }
        }}
      />
      <Field
        label="Escala"
        chosen={scaling}
        choices={offered(SCALES, scaling, scalingText(settings), "Escala personalizada...")}
        onChoose={(id) => {
          const found = SCALES.find((choice) => choice.id === id);
          if (found) {
            change(found.value);
          } else if (id === ASK) {
            setAsks("scale");
          }
        }}
      />
      {asks === "margins" && (
        <MarginsDialog
          margins={settings.margins}
          onAccept={(next) => change({ margins: next })}
          onClose={close}
        />
      )}
      {asks === "scale" && <ScaleDialog scaling={settings} onAccept={change} onClose={close} />}
    </>
  );
}
