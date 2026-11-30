import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// The canonical JSON maps live one directory above this package. Allow Vite to
// resolve them while still running every test fully offline.
const sharedRoot = fileURLToPath(new URL("..", import.meta.url));

export default defineConfig({
  server: {
    fs: {
      allow: [sharedRoot],
    },
  },
  test: {
    environment: "node",
    include: ["tests/**/*.test.ts"],
  },
});
