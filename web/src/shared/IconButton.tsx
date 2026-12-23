import { Icon, type IconName } from "./Icon";

interface Props {
  icon: IconName;
  /** Lo que se lee al pasar el ratón. */
  name: string;
  /** Si se ve hundido; sin él, el botón no tiene estado. */
  pressed?: boolean;
  disabled: boolean;
  press: () => void;
}

export function IconButton({ icon, name, pressed, disabled, press }: Props) {
  return (
    <button
      className="tool"
      disabled={disabled}
      title={name}
      aria-label={name}
      aria-pressed={pressed}
      onClick={press}
    >
      <Icon name={icon} />
    </button>
  );
}
