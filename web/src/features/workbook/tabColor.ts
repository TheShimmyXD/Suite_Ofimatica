/** La letra que Excel pone sobre una pestaña de color: blanca si el color es oscuro. */
export function inkOver(color: string): string {
  const [red, green, blue] = [1, 3, 5].map((at) => parseInt(color.slice(at, at + 2), 16));
  // El rojo puro lleva letra blanca y el verde claro (92D050) negra, como en Excel.
  return 0.299 * red + 0.587 * green + 0.114 * blue < 128 ? "#ffffff" : "#000000";
}
