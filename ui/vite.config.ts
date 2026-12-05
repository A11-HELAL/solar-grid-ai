import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");

  return {
    plugins: [react()],
    define: {
      // Keep the dashboard compatible with both MOCK=1 and VITE_USE_MOCK=1.
      "import.meta.env.MOCK": JSON.stringify(env.MOCK ?? ""),
    },
  };
});
