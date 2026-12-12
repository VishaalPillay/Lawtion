import { fileURLToPath, URL } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { VitePWA } from "vite-plugin-pwa";
import { defineConfig } from "vitest/config";

// Where /api and /ws go, from the shell or the repo's .env, so `npm run dev` needs no arguments:
// LAWTION_API_URL if set (e.g. http://localhost:8000 for uvicorn --reload), else the app that
// `docker compose up` serves on LAWTION_PORT (3000 by default).
const repoRoot = fileURLToPath(new URL("..", import.meta.url));
const env = loadEnv("development", repoRoot, "LAWTION_");
const API_TARGET = env.LAWTION_API_URL || `http://localhost:${env.LAWTION_PORT || "3000"}`;

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      // Custom service worker (src/sw.ts) so we can add offline/outbox logic later.
      strategies: "injectManifest",
      srcDir: "src",
      filename: "sw.ts",
      // "prompt": a new version waits for the lawyer to tap Update (src/lib/pwa/register.ts).
      registerType: "prompt",
      injectRegister: false,
      devOptions: { enabled: false, type: "module" },
      // Install icons are fetched by the browser, not the app: keep the 512s out of the precache.
      includeManifestIcons: false,
      injectManifest: {
        globPatterns: ["**/*.{js,css,html,svg,png,woff2,webmanifest}"],
        // Only precache the scripts we render (Latin UI, Tamil, Hindi); browsers fetch others lazily.
        // Host Grotesk's latin-ext file has no character the UI uses, so it loads only if needed.
        globIgnores: [
          "**/*-{cyrillic,cyrillic-ext,greek,greek-ext,vietnamese}-*.woff2",
          "**/host-grotesk-latin-ext-*.woff2",
          "**/icons/icon-*512.png",
          "**/icons/icon-maskable.svg",
          // iOS fetches launch screens itself.
          "**/splash/*.png",
        ],
      },
      manifest: {
        id: "/",
        name: "LAWTION: your voice munshi",
        short_name: "LAWTION",
        description:
          "Voice-first court diary: speak after a hearing, get the diary entry and the client update.",
        lang: "en-IN",
        start_url: "/?source=pwa",
        scope: "/",
        display: "standalone",
        orientation: "portrait",
        theme_color: "#0b0b0c",
        background_color: "#0b0b0c",
        categories: ["productivity", "business"],
        icons: [
          { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
          {
            src: "/icons/icon-maskable-512.png",
            sizes: "512x512",
            type: "image/png",
            purpose: "maskable",
          },
        ],
        shortcuts: [
          {
            name: "Record hearing update",
            short_name: "Record",
            url: "/capture?source=shortcut",
            icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }],
          },
        ],
      },
    }),
  ],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": { target: API_TARGET, changeOrigin: true },
      "/ws": { target: API_TARGET.replace(/^http/, "ws"), ws: true },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
  },
});
