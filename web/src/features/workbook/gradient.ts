// Un degradado del libro como lo entiende el canvas.
import type { Gradient } from "../../api/types";
import type { Box } from "./paintText";

export function gradientOf(
  pen: CanvasRenderingContext2D,
  { degrees, stops }: Gradient,
  box: Box,
): CanvasGradient {
  const angle = (degrees * Math.PI) / 180;
  const [across, down] = [Math.cos(angle), Math.sin(angle)];
  // La mitad de lo que mide el rectángulo en esa dirección.
  const reach = (Math.abs(across) * box.width + Math.abs(down) * box.height) / 2;
  const [x, y] = [box.left + box.width / 2, box.top + box.height / 2];
  const gradient = pen.createLinearGradient(
    x - across * reach,
    y - down * reach,
    x + across * reach,
    y + down * reach,
  );
  for (const [at, color] of stops) {
    gradient.addColorStop(at, color);
  }
  return gradient;
}
