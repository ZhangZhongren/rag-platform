import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

/** ngrok 等公网域名访问 dev/preview 时需放行（仅主机名，不要协议或路径） */
const tunnelHosts = [
  "localhost",
  "127.0.0.1",
  "stainable-indicatory-kathey.ngrok-free.dev",
];

export default defineConfig({
  base: "/admin/",
  plugins: [vue()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    port: 5173,
    allowedHosts: tunnelHosts,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8080",
        changeOrigin: true,
      },
    },
  },
  preview: {
    allowedHosts: tunnelHosts,
  },
});
