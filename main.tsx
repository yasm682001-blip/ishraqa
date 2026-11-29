import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { Capacitor } from "@capacitor/core";
import { SplashScreen } from "@capacitor/splash-screen";
import { StatusBar, Style } from "@capacitor/status-bar";
import App from "./App";
import "./styles.css";
import { startSyncEngine } from "./offline/syncEngine";

startSyncEngine();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter><App /></BrowserRouter>
  </React.StrictMode>
);

if (Capacitor.isNativePlatform()) {
  void StatusBar.setStyle({ style: Style.Light }).catch((error: unknown) => {
    console.error("تعذر ضبط نمط شريط الحالة", error);
  });
  void StatusBar.setBackgroundColor({ color: "#065F46" }).catch((error: unknown) => {
    console.error("تعذر ضبط لون شريط الحالة", error);
  });
  requestAnimationFrame(() => {
    void SplashScreen.hide().catch((error: unknown) => {
      console.error("تعذر إخفاء شاشة البداية", error);
    });
  });
}
