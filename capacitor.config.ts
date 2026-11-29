import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "com.ishraqa.app",
  appName: "إشراقة",
  webDir: "dist",
  server: {
    androidScheme: "https"
  },
  plugins: {
    SplashScreen: {
      launchShowDuration: 1500,
      backgroundColor: "#065F46",
      showSpinner: false
    },
    StatusBar: {
      backgroundColor: "#065F46",
      style: "LIGHT",
      overlaysWebView: false
    }
  }
};

export default config;
