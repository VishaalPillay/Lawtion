import type { PaintScene } from "@/components/glass/GlassMic";

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim();
}

const withAlpha = (hex: string, alpha: string) =>
  /^#[0-9a-f]{6}$/i.test(hex) ? `${hex}${alpha}` : hex;

/**
 * The scene behind the home glass: the black coat, an ember and amber glow, and the day's one
 * number set huge in dot-matrix like a court hall's display board (your item today, or the
 * date of the next hearing), at `numberY` of the height. The mic stands in front and bends it.
 */
export function homeScene(big: string, numberY: number): PaintScene {
  return (ctx, w, h) => {
    ctx.fillStyle = token("ground") || "#0b0b0c";
    ctx.fillRect(0, 0, w, h);

    const glows: [string, number, number, number, string][] = [
      ["glow-warm", 0.64, 0.34, 0.36, "cc"],
      ["glow-amber", 0.86, 0.2, 0.22, "99"],
      ["glow-cool", 0.18, 0.5, 0.3, "bb"],
    ];
    for (const [name, x, y, r, a] of glows) {
      const color = token(name);
      if (!color) continue;
      const g = ctx.createRadialGradient(x * w, y * h, 0, x * w, y * h, r * h);
      g.addColorStop(0, withAlpha(color, a));
      g.addColorStop(1, withAlpha(color, "00"));
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, w, h);
    }

    const dots = '"Doto", ui-monospace, monospace';
    ctx.font = `600 100px ${dots}`;
    const measured = ctx.measureText(big).width || 120;
    const size = Math.min((100 * w * 0.9) / measured, h * 0.3);
    ctx.font = `600 ${Math.round(size)}px ${dots}`;
    if ("letterSpacing" in ctx) ctx.letterSpacing = `${-0.04 * size}px`;
    ctx.fillStyle = token("led") || "#ffb35c";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(big, w / 2, h * numberY);
  };
}
