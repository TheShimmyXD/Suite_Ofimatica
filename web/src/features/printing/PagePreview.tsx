import { useEffect, useRef, useState } from "react";
import { openPage, type OpenPage } from "./pdfPage";

interface Props {
  /** El PDF de la página; null mientras llega la primera. */
  raw: Uint8Array | null;
  label: string;
  onError: (reason: unknown) => void;
}

/** La página entera, tan grande como quepa. Mientras llega otra se sigue viendo la de antes. */
export function PagePreview({ raw, label, onError }: Props) {
  const room = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [page, setPage] = useState<OpenPage | null>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });

  useEffect(() => {
    const box = room.current;
    if (box === null) {
      return;
    }
    const watcher = new ResizeObserver(([{ contentRect }]) =>
      setSize({ width: contentRect.width, height: contentRect.height }),
    );
    watcher.observe(box);
    return () => watcher.disconnect();
  }, []);

  useEffect(() => {
    if (raw === null) {
      return;
    }
    let left = false;
    let opened: OpenPage | null = null;
    openPage(raw)
      .then((found) => {
        opened = found;
        if (left) {
          found.close();
        } else {
          setPage(found);
        }
      })
      .catch((reason: unknown) => !left && onError(reason));
    return () => {
      left = true;
      opened?.close();
    };
  }, [raw, onError]);

  const share = page && Math.min(size.width / page.width, size.height / page.height);
  const width = page && share ? Math.floor(page.width * share) : 0;
  useEffect(() => {
    if (page === null || width === 0 || canvas.current === null) {
      return;
    }
    // Se pinta aparte y se copia entera: así no se ve a medias.
    const drawn = document.createElement("canvas");
    const shown = canvas.current;
    let left = false;
    const { done, stop } = page.paint(drawn, width * window.devicePixelRatio);
    done
      .then(() => {
        if (!left) {
          shown.width = drawn.width;
          shown.height = drawn.height;
          shown.getContext("2d")?.drawImage(drawn, 0, 0);
          shown.style.width = `${width}px`;
        }
      })
      .catch((reason: unknown) => !left && onError(reason));
    return () => {
      left = true;
      stop();
    };
  }, [page, width, onError]);

  return (
    <div className="paper-room" ref={room}>
      <canvas className="paper" ref={canvas} role="img" aria-label={label} hidden={width === 0} />
    </div>
  );
}
