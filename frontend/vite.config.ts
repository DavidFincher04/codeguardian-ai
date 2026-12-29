import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const proxyTarget = env.VITE_API_PROXY_TARGET || "http://localhost:8000";

  return {
    plugins: [react()],
    resolve: {
      alias: {
        "@": fileURLToPath(new URL("./src", import.meta.url)),
      },
    },
    server: {
      port: 5173,
      proxy: {
        "/api": {
          target: proxyTarget,
          changeOrigin: true,
        },
      },
    },
    build: {
      rollupOptions: {
        output: {
          // Keep the large, feature-specific libraries out of the entry
          // chunk so landing/auth routes do not download Cytoscape or
          // CodeMirror up front, and so no single production chunk crosses
          // Vite's 500 kB warning threshold (W12 integration fix).
          manualChunks(id) {
            if (!id.includes("node_modules")) return undefined;
            if (id.includes("cytoscape")) return "cytoscape";
            // Split CodeMirror core from each language pack so no single
            // lazy-loaded editor chunk exceeds 500 kB after minification.
            if (id.includes("@uiw") || id.includes("node_modules/codemirror/")) {
              return "codemirror-core";
            }
            const languagePack = id.match(
              /node_modules\/(?:@codemirror\/lang-([a-z]+)|@lezer\/([a-z]+))\//,
            );
            if (languagePack) {
              const name = languagePack[1] ?? languagePack[2];
              if (
                ["cpp", "css", "html", "javascript", "json", "python"].includes(
                  name,
                )
              ) {
                return `lang-${name}`;
              }
            }
            if (id.includes("@codemirror") || id.includes("@lezer")) {
              return "codemirror-core";
            }
            if (
              id.includes("react-router") ||
              id.includes("react-dom") ||
              id.includes("/react/") ||
              id.includes("@tanstack") ||
              id.includes("scheduler")
            ) {
              return "react-vendor";
            }
            return "vendor";
          },
        },
      },
    },
    test: {
      environment: "jsdom",
      globals: true,
      setupFiles: "./src/test/setup.ts",
      css: false,
      // Always a single non-interactive run so both `npm test` and
      // `npm test -- --run` exit in CI and local agent sessions.
      watch: false,
    },
  };
});
