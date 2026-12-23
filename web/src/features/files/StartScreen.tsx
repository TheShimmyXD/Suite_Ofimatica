import type { RecentFile } from "../../api/files";
import { Icon } from "../../shared/Icon";
import { RecentList } from "./RecentList";

interface Props {
  ready: boolean;
  recent: RecentFile[];
  onCreate: () => void;
  onChoose: (path: string) => void;
}

/** Lo que se ve sin un libro abierto. */
export function StartScreen({ ready, recent, onCreate, onChoose }: Props) {
  return (
    <main className="empty">
      <div className="start">
        <p>{ready ? "Abre un libro o empieza uno nuevo." : "Preparando..."}</p>
        {ready && (
          <button className="tool start-new" onClick={onCreate}>
            <Icon name="new" />
            Libro nuevo
          </button>
        )}
        {recent.length > 0 && (
          <section aria-label="Libros recientes">
            <h2>Recientes</h2>
            <RecentList recent={recent} onChoose={onChoose} />
          </section>
        )}
      </div>
    </main>
  );
}
