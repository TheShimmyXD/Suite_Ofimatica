import { STANDARD_COLORS } from "./formatButtons";

interface Props {
  /** Para qué es el color. */
  name: string;
  /** Cómo se llama no tener color. */
  none: string;
  /** Por color del tema del libro, sus tonos. */
  theme: string[][];
  /** El que muestra el selector del sistema al abrirse, en #rrggbb. */
  value: string;
  /** En #rrggbb; null para no tener color. */
  onChoose: (color: string | null) => void;
}

/** Los colores que ofrece Excel: ninguno, los del tema, los estándar y cualquier otro. */
export function ColorChoices({ name, none, theme, value, onChoose }: Props) {
  const swatches = (colors: string[]) =>
    colors.map((color, index) => (
      <button
        key={index}
        className="swatch"
        style={{ background: color }}
        title={color}
        aria-label={`${name}: ${color}`}
        onClick={() => onChoose(color)}
      />
    ));

  return (
    <>
      <button className="menu-item" onClick={() => onChoose(null)}>
        {none}
      </button>
      <p>Colores del tema</p>
      <div className="palette">
        {theme.map((shades, index) => (
          <div key={index}>{swatches(shades)}</div>
        ))}
      </div>
      <p>Colores estándar</p>
      <div className="palette">{swatches(STANDARD_COLORS)}</div>
      <label className="menu-item">
        Más colores...
        <input
          type="color"
          value={value}
          aria-label={`${name}: otro color`}
          onChange={(event) => onChoose(event.target.value)}
        />
      </label>
    </>
  );
}
