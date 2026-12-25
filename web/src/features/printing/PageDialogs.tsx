import { useState } from "react";
import type { Margins } from "../../api/printing";
import { FormDialog } from "../../shared/FormDialog";
import { fromCentimeters, inCentimeters, wholeNumber, type Scaling } from "./pageChoices";

const SIDES: { side: keyof Margins; label: string }[] = [
  { side: "top", label: "Superior" },
  { side: "bottom", label: "Inferior" },
  { side: "left", label: "Izquierdo" },
  { side: "right", label: "Derecho" },
  { side: "header", label: "Encabezado" },
  { side: "footer", label: "Pie de página" },
];

interface MarginsProps {
  margins: Margins;
  onAccept: (margins: Margins) => void;
  onClose: () => void;
}

export function MarginsDialog({ margins, onAccept, onClose }: MarginsProps) {
  const [texts, setTexts] = useState(
    () => new Map(SIDES.map(({ side }) => [side, inCentimeters(margins[side])])),
  );
  const values = SIDES.map(({ side }) => {
    const text = texts.get(side) ?? "";
    // Lo que no se tocó sigue exacto: en centímetros se ve redondeado.
    return [side, text === inCentimeters(margins[side]) ? margins[side] : fromCentimeters(text)];
  });
  const canAccept = values.every(([, value]) => value !== null);
  const accept = () => onAccept(Object.fromEntries(values) as unknown as Margins);
  return (
    <FormDialog
      title="Márgenes personalizados"
      canAccept={canAccept}
      onAccept={accept}
      onClose={onClose}
    >
      <p>En centímetros.</p>
      <div className="page-fields">
        {SIDES.map(({ side, label }, place) => (
          <label key={side}>
            {label}
            <input
              type="text"
              inputMode="decimal"
              data-first={place === 0 || undefined}
              value={texts.get(side)}
              onFocus={({ target }) => target.select()}
              onChange={({ target }) => setTexts(new Map(texts).set(side, target.value))}
            />
          </label>
        ))}
      </div>
    </FormDialog>
  );
}

const SCALE = { least: 10, most: 400 };
const MOST_PAGES = 32767;

interface ScaleProps {
  scaling: Scaling;
  onAccept: (scaling: Scaling) => void;
  onClose: () => void;
}

/** 0 páginas se escribe dejando el campo vacío, como en Excel. */
const pagesOf = (text: string) => (text.trim() === "" ? 0 : wholeNumber(text, 1, MOST_PAGES));
const pagesText = (pages: number) => (pages === 0 ? "" : String(pages));

export function ScaleDialog({ scaling, onAccept, onClose }: ScaleProps) {
  const [fits, setFits] = useState(scaling.fit !== null);
  const [scale, setScale] = useState(String(scaling.scale));
  const [wide, setWide] = useState(pagesText(scaling.fit?.[0] ?? 1));
  const [tall, setTall] = useState(pagesText(scaling.fit?.[1] ?? 1));
  const percent = wholeNumber(scale, SCALE.least, SCALE.most);
  const [across, down] = [pagesOf(wide), pagesOf(tall)];
  const canAccept = fits ? across !== null && down !== null : percent !== null;
  const accept = () =>
    onAccept(
      fits
        ? { scale: scaling.scale, fit: [across ?? 0, down ?? 0] }
        : { scale: percent ?? scaling.scale, fit: null },
    );
  return (
    <FormDialog
      title="Escala personalizada"
      canAccept={canAccept}
      onAccept={accept}
      onClose={onClose}
    >
      <div className="page-scales">
        <label>
          <input type="radio" name="scaling" checked={!fits} onChange={() => setFits(false)} />
          Ajustar al
        </label>
        <input
          type="text"
          inputMode="numeric"
          aria-label="Porcentaje"
          data-first={!fits || undefined}
          value={scale}
          onFocus={() => setFits(false)}
          onChange={({ target }) => setScale(target.value)}
        />
        <span>% del tamaño normal</span>
        <label>
          <input type="radio" name="scaling" checked={fits} onChange={() => setFits(true)} />
          Ajustar a
        </label>
        <input
          type="text"
          inputMode="numeric"
          aria-label="Páginas de ancho"
          data-first={fits || undefined}
          value={wide}
          onFocus={() => setFits(true)}
          onChange={({ target }) => setWide(target.value)}
        />
        <span>
          páginas de ancho por
          <input
            type="text"
            inputMode="numeric"
            aria-label="Páginas de alto"
            value={tall}
            onFocus={() => setFits(true)}
            onChange={({ target }) => setTall(target.value)}
          />
          de alto
        </span>
      </div>
      <p>Vacío, las páginas que hagan falta.</p>
    </FormDialog>
  );
}
