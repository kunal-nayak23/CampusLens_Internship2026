import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.VITE_PROXY_TARGET || "http://127.0.0.1:8000";
  return {
    plugins: [react()],
    server: {
      port: 5173,
      // changeOrigin stays off: the API compares the browser's Origin with the Host it sees to refuse
      // requests from other websites, so this works on any dev-server port.
      proxy: { "/api": { target, changeOrigin: false } },
    },
  };
});
