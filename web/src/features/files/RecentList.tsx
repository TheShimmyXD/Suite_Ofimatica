import type { RecentFile } from "../../api/files";
import { momentText } from "../../shared/moment";

interface Props {
  recent: RecentFile[];
  onChoose: (path: string) => void;
}

/** Los libros abiertos hace poco, del más nuevo al más viejo. */
export function RecentList({ recent, onChoose }: Props) {
  return recent.map(({ path, name, folder, when }) => (
    <button key={path} className="recent" title={path} onClick={() => onChoose(path)}>
      <span>{name}</span>
      <small>{momentText(when)}</small>
      <small className="folder">{folder}</small>
    </button>
  ));
}
