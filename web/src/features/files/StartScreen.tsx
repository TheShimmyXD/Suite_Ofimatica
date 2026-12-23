import type { RecentFile } from "../../api/files";
import { RecentList } from "./RecentList";

interface Props {
  ready: boolean;
  recent: RecentFile[];
  onChoose: (path: string) => void;
}

/** Lo que se ve sin un libro abierto. */
export function StartScreen({ ready, recent, onChoose }: Props) {
  return (
    <main className="empty">
      <div className="start">
        <p>{ready ? "Abre un libro para empezar." : "Preparando…"}</p>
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
