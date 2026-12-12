import type { PaintScene } from "@/components/glass/GlassMic";

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim();
}

const withAlpha = (hex: string, alpha: string) =>
  /^#[0-9a-f]{6}$/i.test(hex) ? `${hex}${alpha}` : hex;

/**
 * The scene behind the home glass: the black coat and an ember, amber and cool glow for the
 * mic to bend. Nothing to read in it: what's next is said in words on the board below.
 */
export function homeScene(): PaintScene {
  return (ctx, w, h) => {
    ctx.fillStyle = token("ground") || "#0b0b0c";
    ctx.fillRect(0, 0, w, h);

    const glows: [string, number, number, number, string][] = [
      ["glow-warm", 0.64, 0.26, 0.34, "cc"],
      ["glow-amber", 0.84, 0.14, 0.2, "99"],
      ["glow-cool", 0.2, 0.36, 0.28, "bb"],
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
  };
}
