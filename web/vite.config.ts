/// <reference types="vitest" />
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
export default defineConfig({ plugins: [react()], server: { port: 5173, fs: { allow: [".."] } }, test: { environment: "jsdom", globals: false, restoreMocks: true, setupFiles: ["src/test/setup.ts"] } });
