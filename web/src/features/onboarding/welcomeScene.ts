import type { PaintScene } from "@/components/glass/GlassMic";

/** Where the wordmark's baseline sits, as a share of the stage height. The DOM fallback matches it. */
export const WORDMARK_BASELINE = 0.56;
export const WORDMARK = "lawtion";

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim();
}

/** `#rrggbb` plus an alpha byte, so glow gradients fade without darkening at the edge. */
function withAlpha(hex: string, alpha: string): string {
  return /^#[0-9a-f]{6}$/i.test(hex) ? `${hex}${alpha}` : hex;
}

/**
 * The scene behind the welcome glass: fog ground, three soft glows and the thin lowercase
 * wordmark (Style 2 Calm). The mic stands over the top half of the word and bends it.
 */
export const paintWelcomeScene: PaintScene = (ctx, w, h) => {
  ctx.fillStyle = token("ground") || "#e6e9e6";
  ctx.fillRect(0, 0, w, h);

  const glows: [string, number, number, number][] = [
    ["glow-warm", 0.66, 0.46, 0.55],
    ["glow-amber", 0.86, 0.3, 0.4],
    ["glow-cool", 0.28, 0.6, 0.38],
  ];
  for (const [name, x, y, r] of glows) {
    const color = token(name);
    if (!color) continue;
    const cx = x * w;
    const cy = y * h;
    const radius = r * w;
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, radius);
    g.addColorStop(0, withAlpha(color, "e6"));
    g.addColorStop(1, withAlpha(color, "00"));
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fill();
  }

  const family = '"Host Grotesk Variable", system-ui, sans-serif';
  ctx.font = `300 100px ${family}`;
  const measured = ctx.measureText(WORDMARK).width || 340;
  const size = Math.min((100 * w * 0.9) / measured, h * 0.22);
  ctx.font = `300 ${Math.round(size)}px ${family}`;
  if ("letterSpacing" in ctx) ctx.letterSpacing = `${-0.04 * size}px`;
  ctx.fillStyle = token("type-giant") || "#1a1c1b";
  ctx.textAlign = "center";
  ctx.textBaseline = "alphabetic";
  ctx.fillText(WORDMARK, w / 2, h * WORDMARK_BASELINE);
};
