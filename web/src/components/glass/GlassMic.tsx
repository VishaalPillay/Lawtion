import { type ReactNode, type RefObject, useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { FRAGMENT_SHADER, VERTEX_SHADER } from "./shader";

/**
 * Values the render loop reads every frame, so scroll position or the voice level can drive
 * the glass without a React re-render.
 */
export interface GlassControls {
  /**
   * Camera distance. Larger is further away; under about 0.2 it is through the glass, which
   * is clear from inside.
   */
  zoom: number;
  /** Vertical offset of the mic in world units (positive is up). */
  lift: number;
  /** 0 = idle sway and cursor tilt, 1 = standing straight (scroll straightens it). */
  straighten: number;
  /** Voice level 0..1. Brightens the rim light while listening. */
  level: number;
  /**
   * Turn on the stand, in radians, on top of the sway. The mic looks the same every half
   * turn (Math.PI), so it can come to rest at any multiple of that.
   */
  spin?: number;
  /** 1 (the default) paints the scene behind the mic; 0 leaves only the mic (`seeThrough`). */
  backdrop?: number;
  /** True while the stage is fully covered (the docket slid over it): skip drawing frames. */
  paused?: boolean;
}

/** Paints the scene the glass refracts, in CSS pixels. Called on mount, resize and font load. */
export type PaintScene = (ctx: CanvasRenderingContext2D, width: number, height: number) => void;

interface GlassMicProps {
  paintScene: PaintScene;
  controls: RefObject<GlassControls>;
  /** Corner radius of the mic head: 0.18 is the soft Calm pebble, 0.05 the crisp Bold one. */
  roundness?: number;
  /** Rendered under the canvas. It is all that shows when WebGL is unavailable. */
  fallback: ReactNode;
  /** Change it to repaint the scene (a ticking timer behind the glass, say). */
  sceneKey?: string | number;
  /** The canvas can be see-through, for `controls.backdrop` to clear. Fixed once mounted. */
  seeThrough?: boolean;
  className?: string;
}

const UNIFORMS = ["T", "S", "P", "A", "Rr", "G", "Z", "B"] as const;
type Uniform = (typeof UNIFORMS)[number];

function compile(gl: WebGLRenderingContext, type: number, source: string) {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  return gl.getShaderParameter(shader, gl.COMPILE_STATUS) ? shader : null;
}

function createProgram(gl: WebGLRenderingContext) {
  const vs = compile(gl, gl.VERTEX_SHADER, VERTEX_SHADER);
  const fs = compile(gl, gl.FRAGMENT_SHADER, FRAGMENT_SHADER);
  const program = gl.createProgram();
  if (!vs || !fs || !program) return null;
  gl.attachShader(program, vs);
  gl.attachShader(program, fs);
  gl.linkProgram(program);
  return gl.getProgramParameter(program, gl.LINK_STATUS) ? program : null;
}

export function prefersReducedMotion() {
  return (
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true
  );
}

/**
 * The glass mic, LAWTION's hero object (Style 2 GlassHero, shaped as a studio microphone).
 * One per screen. It must sit over type or glow, never flat colour, so `paintScene` should
 * draw the wordmark, the timer or the glow blobs it bends.
 */
export function GlassMic({
  paintScene,
  controls,
  roundness = 0.18,
  fallback,
  sceneKey,
  seeThrough = false,
  className,
}: GlassMicProps) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const paintRef = useRef(paintScene);
  paintRef.current = paintScene;
  const repaintRef = useRef<(() => void) | null>(null);
  const [failed, setFailed] = useState(false);

  // biome-ignore lint/correctness/useExhaustiveDependencies: sceneKey is the repaint trigger.
  useEffect(() => {
    repaintRef.current?.();
  }, [sceneKey]);

  useEffect(() => {
    const wrap = wrapRef.current;
    const canvas = canvasRef.current;
    if (!wrap || !canvas) return;

    let gl: WebGLRenderingContext | null = null;
    try {
      gl = canvas.getContext("webgl", { antialias: false, alpha: seeThrough });
    } catch {
      gl = null;
    }
    const program = gl ? createProgram(gl) : null;
    if (!gl || !program) {
      setFailed(true);
      return;
    }
    const ctx3d = gl;
    // biome-ignore lint/correctness/useHookAtTopLevel: WebGL's useProgram, not a React hook.
    ctx3d.useProgram(program);

    ctx3d.bindBuffer(ctx3d.ARRAY_BUFFER, ctx3d.createBuffer());
    ctx3d.bufferData(
      ctx3d.ARRAY_BUFFER,
      new Float32Array([-1, -1, 3, -1, -1, 3]),
      ctx3d.STATIC_DRAW,
    );
    const position = ctx3d.getAttribLocation(program, "p");
    ctx3d.enableVertexAttribArray(position);
    ctx3d.vertexAttribPointer(position, 2, ctx3d.FLOAT, false, 0, 0);

    const u = Object.fromEntries(
      UNIFORMS.map((n) => [n, ctx3d.getUniformLocation(program, n)]),
    ) as Record<Uniform, WebGLUniformLocation | null>;

    const texture = ctx3d.createTexture();
    ctx3d.bindTexture(ctx3d.TEXTURE_2D, texture);
    ctx3d.texParameteri(ctx3d.TEXTURE_2D, ctx3d.TEXTURE_MIN_FILTER, ctx3d.LINEAR);
    ctx3d.texParameteri(ctx3d.TEXTURE_2D, ctx3d.TEXTURE_MAG_FILTER, ctx3d.LINEAR);
    ctx3d.texParameteri(ctx3d.TEXTURE_2D, ctx3d.TEXTURE_WRAP_S, ctx3d.CLAMP_TO_EDGE);
    ctx3d.texParameteri(ctx3d.TEXTURE_2D, ctx3d.TEXTURE_WRAP_T, ctx3d.CLAMP_TO_EDGE);

    const scene = document.createElement("canvas");
    const still = prefersReducedMotion();
    const t0 = performance.now();
    const cur = { x: 0, y: 0 };
    let pointer: { x: number; y: number } | null = null;
    let cssW = 1;
    let cssH = 1;
    let raf = 0;

    const draw = (now: number) => {
      const c = controls.current;
      const t = still ? 0 : (now - t0) / 1000;
      const goal = pointer ?? { x: Math.sin(t * 0.45) * 0.4, y: Math.cos(t * 0.32) * 0.2 };
      cur.x += (goal.x - cur.x) * 0.06;
      cur.y += (goal.y - cur.y) * 0.06;
      const loose = 1 - c.straighten;
      const w = canvas.width;
      const h = canvas.height;
      ctx3d.uniform2f(u.S, w, h);
      ctx3d.uniform2f(u.P, cur.x * 0.1 * (w / h) * loose, c.lift + cur.y * 0.04 * loose);
      ctx3d.uniform2f(
        u.A,
        (Math.sin(t * 0.5) * 0.55 + cur.x * 0.8) * loose + (c.spin ?? 0),
        (0.12 + Math.sin(t * 0.37) * 0.06 - cur.y * 0.3) * loose,
      );
      ctx3d.uniform1f(u.Rr, roundness);
      ctx3d.uniform1f(u.G, 0.32 + c.level * 0.45);
      ctx3d.uniform1f(u.Z, c.zoom);
      ctx3d.uniform1f(u.B, c.backdrop ?? 1);
      ctx3d.drawArrays(ctx3d.TRIANGLES, 0, 3);
    };

    const paint = () => {
      const ctx2d = scene.getContext("2d");
      if (!ctx2d) return;
      const scale = scene.width / cssW;
      ctx2d.setTransform(scale, 0, 0, scale, 0, 0);
      paintRef.current(ctx2d, cssW, cssH);
      ctx3d.bindTexture(ctx3d.TEXTURE_2D, texture);
      ctx3d.pixelStorei(ctx3d.UNPACK_FLIP_Y_WEBGL, true);
      ctx3d.texImage2D(ctx3d.TEXTURE_2D, 0, ctx3d.RGBA, ctx3d.RGBA, ctx3d.UNSIGNED_BYTE, scene);
      // Draw straight away: a WebGL canvas is black until its first frame, and the animation
      // loop can be delayed (background tab, slow phone), which would flash black on load.
      draw(performance.now());
    };

    const resize = () => {
      const box = wrap.getBoundingClientRect();
      cssW = Math.max(1, box.width);
      cssH = Math.max(1, box.height);
      // Style 2 renders the glass at 0.8x device pixels.
      const scale = Math.min(window.devicePixelRatio || 1, 2) * 0.8;
      canvas.width = scene.width = Math.round(cssW * scale);
      canvas.height = scene.height = Math.round(cssH * scale);
      ctx3d.viewport(0, 0, canvas.width, canvas.height);
      paint();
    };

    const loop = (now: number) => {
      if (!controls.current.paused) draw(now);
      raf = requestAnimationFrame(loop);
    };
    const start = () => {
      if (!still && !raf) raf = requestAnimationFrame(loop);
    };
    const stop = () => {
      cancelAnimationFrame(raf);
      raf = 0;
    };
    const onVisibility = () => (document.hidden ? stop() : start());
    const onPointer = (e: PointerEvent) => {
      const box = wrap.getBoundingClientRect();
      pointer = {
        x: ((e.clientX - box.left) / box.width - 0.5) * 2,
        y: -((e.clientY - box.top) / box.height - 0.5) * 2,
      };
    };
    const onLeave = () => {
      pointer = null;
    };

    resize();
    start();
    repaintRef.current = paint;
    void document.fonts?.ready.then(paint);
    const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(resize) : null;
    observer?.observe(wrap);
    wrap.addEventListener("pointermove", onPointer);
    wrap.addEventListener("pointerleave", onLeave);
    document.addEventListener("visibilitychange", onVisibility);

    return () => {
      stop();
      repaintRef.current = null;
      observer?.disconnect();
      wrap.removeEventListener("pointermove", onPointer);
      wrap.removeEventListener("pointerleave", onLeave);
      document.removeEventListener("visibilitychange", onVisibility);
      // iOS caps live WebGL contexts, so free this one once the canvas has really left the
      // page. Checking after a tick keeps it alive through React's StrictMode remount.
      setTimeout(() => {
        if (!canvas.isConnected) ctx3d.getExtension("WEBGL_lose_context")?.loseContext();
      }, 0);
    };
  }, [controls, roundness, seeThrough]);

  return (
    <div ref={wrapRef} className={cn("relative overflow-hidden", className)}>
      {fallback}
      {/* biome-ignore lint/a11y/noAriaHiddenOnFocusable: the canvas is never focusable; it only paints the glass over the fallback text. */}
      <canvas
        ref={canvasRef}
        aria-hidden="true"
        className={cn("absolute inset-0 block size-full", failed && "hidden")}
      />
    </div>
  );
}
