import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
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

export default defineConfig({
  plugins: [react(), tailwindcss()],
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
