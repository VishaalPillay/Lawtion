/** Motion helpers for Style 2's three curves. CSS uses the same curves as --ease-* tokens. */

export const clamp01 = (x: number) => Math.min(1, Math.max(0, x));

export function smoothstep(edge0: number, edge1: number, x: number) {
  const t = clamp01((x - edge0) / (edge1 - edge0));
  return t * t * (3 - 2 * t);
}

/** A CSS cubic-bezier as a JS easing function (Newton's method on x). */
export function cubicBezier(x1: number, y1: number, x2: number, y2: number) {
  const cx = 3 * x1;
  const bx = 3 * (x2 - x1) - cx;
  const ax = 1 - cx - bx;
  const cy = 3 * y1;
  const by = 3 * (y2 - y1) - cy;
  const ay = 1 - cy - by;
  const sampleX = (t: number) => ((ax * t + bx) * t + cx) * t;
  const sampleY = (t: number) => ((ay * t + by) * t + cy) * t;
  const slopeX = (t: number) => (3 * ax * t + 2 * bx) * t + cx;
  return (x: number) => {
    let t = clamp01(x);
    for (let i = 0; i < 8; i++) {
      const err = sampleX(t) - x;
      const slope = slopeX(t);
      if (Math.abs(err) < 1e-5 || slope === 0) break;
      t = clamp01(t - err / slope);
    }
    return sampleY(t);
  };
}

/** Portals: slow gather, fast rush, soft landing. */
export const easePortal = cubicBezier(0.75, 0, 0.15, 1);

export const PORTAL_MS = 1200;
