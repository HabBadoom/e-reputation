import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// Unit tests of pure functions (lib/**/*.test.ts). Components are checked by typecheck,
// lint and the build.
export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  test: { include: ["src/**/*.test.ts"], environment: "node" },
});
