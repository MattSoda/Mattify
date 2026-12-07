import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  init,
  isTMA,
  miniApp,
  viewport,
  retrieveRawInitData,
} from "@telegram-apps/sdk-react";

import App from "./App";
import "./styles.css";

let initData: string | undefined;
let runningInTelegram = false;
try {
  runningInTelegram = isTMA();
  if (runningInTelegram) {
    init();
    initData = retrieveRawInitData();
  }
} catch (error) {
  console.error("Could not read Telegram launch data", error);
}

const queryClient = new QueryClient();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App initData={initData} />
    </QueryClientProvider>
  </StrictMode>,
);

async function initializeTelegramComponents() {
  try {
    if (miniApp.mount.isAvailable()) {
      await miniApp.mount();
    }
    if (viewport.mount.isAvailable()) {
      await viewport.mount();
    }
    if (miniApp.setHeaderColor.isAvailable()) {
      miniApp.setHeaderColor("#090D16");
    }
    if (viewport.expand.isAvailable()) {
      viewport.expand();
    }
  } catch (error) {
    console.error("Could not initialize Telegram Mini App components", error);
  } finally {
    if (miniApp.ready.isAvailable()) {
      miniApp.ready();
    }
  }
}

if (runningInTelegram) {
  void initializeTelegramComponents();
}
