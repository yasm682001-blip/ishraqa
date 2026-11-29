import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      includeAssets: ["favicon.svg"],
      manifest: {
        name: "إشراقة - ISHRAQA",
        short_name: "إشراقة",
        description: "منصة إدارة البناء التربوي وإعداد القادة",
        lang: "ar",
        dir: "rtl",
        theme_color: "#065F46",
        background_color: "#f5f8f6",
        display: "standalone",
        start_url: "/",
        icons: [{ src: "/favicon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" }]
      },
      workbox: { navigateFallback: "/index.html" }
    })
  ],
  server: { port: 5173 }
});
