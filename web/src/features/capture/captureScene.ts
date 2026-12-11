import type { PaintScene } from "@/components/glass/GlassMic";

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim();
}

const withAlpha = (hex: string, alpha: string) =>
  /^#[0-9a-f]{6}$/i.test(hex) ? `${hex}${alpha}` : hex;

/** "0:06" from milliseconds: the recording time behind the glass on Capture. */
export function clock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/**
 * The scene behind the glass on Capture, painted for the whole screen: the black coat, three
 * glows gathered round the dial (so the words above stay on plain black), and the recording
 * time in dot-matrix like a hall's display board, centred where the mic stands (`cy`, a share
 * of the height). The mic bends it.
 */
export function captureScene(label: string, cy: number, size: number): PaintScene {
  return (ctx, w, h) => {
    ctx.fillStyle = token("ground") || "#0b0b0c";
    ctx.fillRect(0, 0, w, h);
    const y = cy * h;
    const glows: [string, number, number, number, string][] = [
      ["glow-warm", 0.6, y - size * 0.12, size * 0.62, "c4"],
      ["glow-amber", 0.84, y - size * 0.42, size * 0.4, "8c"],
      ["glow-cool", 0.2, y + size * 0.12, size * 0.5, "b0"],
    ];
    for (const [name, x, gy, r, a] of glows) {
      const color = token(name);
      if (!color) continue;
      const g = ctx.createRadialGradient(x * w, gy, 0, x * w, gy, r);
      g.addColorStop(0, withAlpha(color, a));
      g.addColorStop(1, withAlpha(color, "00"));
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, w, h);
    }

    const dots = '"Doto", ui-monospace, monospace';
    const px = Math.round(size * 0.36);
    ctx.font = `600 ${px}px ${dots}`;
    if ("letterSpacing" in ctx) ctx.letterSpacing = `${-0.04 * px}px`;
    ctx.fillStyle = token("led") || "#ffb35c";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(label, w / 2, y);
  };
}
