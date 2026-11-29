import type { PaintScene } from "@/components/glass/GlassMic";

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim();
}

const withAlpha = (hex: string, alpha: string) =>
  /^#[0-9a-f]{6}$/i.test(hex) ? `${hex}${alpha}` : hex;

/** "0:06" from milliseconds. */
export function clock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/**
 * The scene behind the glass mic on Capture: soft glows and the recording timer in thin
 * type, which the mic bends (Style 2: glass always sits over type or glow).
 */
export function timerScene(label: string): PaintScene {
  return (ctx, w, h) => {
    ctx.fillStyle = token("ground") || "#e6e9e6";
    ctx.fillRect(0, 0, w, h);
    const glows: [string, number, number, number][] = [
      ["glow-warm", 0.6, 0.5, 0.46],
      ["glow-amber", 0.78, 0.38, 0.32],
      ["glow-cool", 0.32, 0.6, 0.36],
    ];
    for (const [name, x, y, r] of glows) {
      const color = token(name);
      if (!color) continue;
      // Radii scale with the height so every glow fades out before the stage edge.
      const g = ctx.createRadialGradient(x * w, y * h, 0, x * w, y * h, r * h);
      g.addColorStop(0, withAlpha(color, "e6"));
      g.addColorStop(1, withAlpha(color, "00"));
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(x * w, y * h, r * h, 0, Math.PI * 2);
      ctx.fill();
    }
    const family = '"Host Grotesk Variable", system-ui, sans-serif';
    const size = Math.min(h * 0.5, w * 0.32);
    ctx.font = `300 ${Math.round(size)}px ${family}`;
    if ("letterSpacing" in ctx) ctx.letterSpacing = `${-0.05 * size}px`;
    ctx.fillStyle = token("ink") || "#1a1c1b";
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    ctx.fillText(label, w / 2, h * 0.68);
  };
}
