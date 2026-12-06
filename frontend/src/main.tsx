import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  init,
  miniApp,
  viewport,
  retrieveRawInitData,
} from "@telegram-apps/sdk-react";

import App from "./App";
import "./styles.css";

init();
miniApp.mount();
miniApp.ready();
miniApp.setHeaderColor("#090D16");
viewport.mount();
viewport.expand();
const initData = retrieveRawInitData();

const queryClient = new QueryClient();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App initData={initData} />
    </QueryClientProvider>
  </StrictMode>,
);
