import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const shared = path.resolve(here, "../shared/typescript/src");

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: [
      { find: /^@beast\/shared$/, replacement: path.join(shared, "index.ts") },
      { find: /^@beast\/shared\//, replacement: `${shared}/` },
    ],
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["tests/setup.ts"],
    include: ["tests/**/*.test.{ts,tsx}"],
    css: false,
  },
});
