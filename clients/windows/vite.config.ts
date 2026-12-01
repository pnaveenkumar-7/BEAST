import { fileURLToPath } from "node:url";
import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const here = path.dirname(fileURLToPath(import.meta.url));
const shared = path.resolve(here, "../shared/typescript/src");

// Tauri expects a fixed development port and serves the built assets from dist/.
export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  resolve: {
    alias: [
      { find: /^@beast\/shared$/, replacement: path.join(shared, "index.ts") },
      { find: /^@beast\/shared\//, replacement: `${shared}/` },
    ],
  },
  server: {
    port: 1420,
    strictPort: true,
    watch: { ignored: ["**/src-tauri/**"] },
  },
  build: {
    target: "chrome120",
    sourcemap: false,
  },
});
