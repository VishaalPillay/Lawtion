import { createRootRoute, createRoute, createRouter, Outlet } from "@tanstack/react-router";
import { BottomNav } from "@/components/layout/BottomNav";
import { CapturePage } from "@/routes/CapturePage";
import { CasesPage, TasksPage, TodayPage } from "@/routes/placeholders";
import { SettingsPage } from "@/routes/SettingsPage";

const rootRoute = createRootRoute({
  component: () => (
    <>
      <Outlet />
      <BottomNav />
    </>
  ),
});

const routes = [
  createRoute({ getParentRoute: () => rootRoute, path: "/", component: TodayPage }),
  createRoute({ getParentRoute: () => rootRoute, path: "/capture", component: CapturePage }),
  createRoute({ getParentRoute: () => rootRoute, path: "/cases", component: CasesPage }),
  createRoute({ getParentRoute: () => rootRoute, path: "/tasks", component: TasksPage }),
  createRoute({ getParentRoute: () => rootRoute, path: "/settings", component: SettingsPage }),
];

export const router = createRouter({ routeTree: rootRoute.addChildren(routes) });

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
