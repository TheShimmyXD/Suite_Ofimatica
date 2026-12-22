// Las imágenes del libro ya descifradas. Cada una se pide una vez, cuando se va a pintar.

export type Picture = ImageBitmap;
type Load = (part: string) => Promise<Picture>;

export class PictureStore {
  /** null es que no se pudo mostrar. */
  private readonly pictures = new Map<string, Picture | null>();
  private readonly asked = new Set<string>();
  private readonly listeners = new Set<() => void>();

  constructor(private readonly load: Load) {}

  /** undefined mientras llega: la primera vez la pide, y avisa cuando esté. */
  get(part: string): Picture | null | undefined {
    if (!this.asked.has(part)) {
      this.asked.add(part);
      void this.fetch(part);
    }
    return this.pictures.get(part);
  }

  /** Devuelve con qué dejar de escuchar. */
  subscribe(listener: () => void): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  private async fetch(part: string): Promise<void> {
    // Una que falla (un EMF, por ejemplo) no es un error de la hoja: se pinta su recuadro.
    this.pictures.set(part, await this.load(part).catch(() => null));
    this.listeners.forEach((listener) => listener());
  }
}
