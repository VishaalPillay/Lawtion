import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { listenForInstall } from "@/lib/pwa/install";
import { registerServiceWorker } from "@/lib/pwa/register";
import { router } from "@/router";
import "@/styles.css";

const queryClient = new QueryClient({
  defaultOptions: {
    // "always": with no signal, a request fails at once instead of TanStack Query pausing it
    // until the phone is back online. The app then answers for itself: the diary falls back
    // to the copy kept on the phone, and a new update is kept in the outbox, not left
    // spinning on "Understanding…".
    queries: { retry: 1, refetchOnWindowFocus: false, networkMode: "always" },
    mutations: { networkMode: "always" },
  },
});

// Before the first render: Chrome offers install once, early.
listenForInstall();

const root = document.getElementById("root");
if (!root) throw new Error("#root missing");

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);

void registerServiceWorker();
