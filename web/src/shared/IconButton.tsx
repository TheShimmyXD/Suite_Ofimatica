import { Icon, type IconName } from "./Icon";

interface Props {
  icon: IconName;
  /** Lo que se lee al pasar el ratón. */
  name: string;
  /** Si se ve hundido; sin él, el botón no tiene estado. */
  pressed?: boolean;
  disabled: boolean;
  press: () => void;
  /** El doble clic. Antes llegan sus dos clics. */
  pressTwice?: () => void;
}

export function IconButton({ icon, name, pressed, disabled, press, pressTwice }: Props) {
  return (
    <button
      className="tool"
      disabled={disabled}
      title={name}
      aria-label={name}
      aria-pressed={pressed}
      onClick={press}
      onDoubleClick={pressTwice}
    >
      <Icon name={icon} />
    </button>
  );
}
