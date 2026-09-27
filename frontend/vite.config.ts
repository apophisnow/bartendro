import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import legacy from "@vitejs/plugin-legacy";
import { legacyCss } from "./legacyCss.ts";
import tailwindcss from "@tailwindcss/vite";

// Where the Flask backend lives. Defaults to a local dev server; point it at
// the real machine to test against hardware, e.g.
//
//   BARTENDRO=http://10.0.0.1 npm run dev        (joined to the bartendro AP)
//   BARTENDRO=http://bartendro.local npm run dev (bartendro joined to your LAN)
const target = process.env.BARTENDRO || "http://127.0.0.1:8080";

// The device serves over plain HTTP with a self-signed-free setup; if someone
// points this at an https host, don't fail the handshake over its certificate.
const secure = false;

// The oldest screen on the bar: an iPad Air stuck on iOS 12.5, where every
// browser is Safari 12 underneath whatever it calls itself. It understands ES
// modules, so rather than a second SystemJS build for it, the one build is
// lowered to what it parses and core-js fills in what it lacks at runtime.
// Anything newer than that syntax is a SyntaxError on load: a blank page.
//
// The stylesheet is the other half, and legacyCss.ts has it. The modern one is
// left at Vite's default -- which plugin-legacy would otherwise drag down with
// the scripts -- because only browsers past Tailwind's floor are given it.

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    legacy({
      renderLegacyChunks: false,
      modernTargets: [
        "ios_saf >= 12",
        "safari >= 12",
        "chrome >= 64",
        "firefox >= 67",
        "edge >= 79",
      ],
      modernPolyfills: true,
    }),
    legacyCss(),
  ],
  build: { cssTarget: ["chrome111", "edge111", "firefox114", "safari16.4", "ios16.4"] },
  resolve: {
    alias: {
      "@": new URL("./src", import.meta.url).pathname,
    },
  },
  server: {
    proxy: {
      "/ws": { target, changeOrigin: true, secure },
      // Only Flask's own auth endpoints. Everything else under /admin is a
      // client-side route -- proxying all of /admin makes the admin pages 404
      // on refresh or a pasted link, since Flask has no such routes.
      "^/admin/(login|logout)$": { target, changeOrigin: true, secure },
      // Flask serves uploaded drink images out of content/static
      "/static": { target, changeOrigin: true, secure },
    },
  },
});
