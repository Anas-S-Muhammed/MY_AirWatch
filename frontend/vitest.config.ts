import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
    // jsdom environment startup is slow on constrained machines; the default
    // 5s per-test budget flakes even though assertions are instantaneous.
    testTimeout: 20000,
  },
});
