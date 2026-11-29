import {
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  redirect,
  useRouterState,
} from "@tanstack/react-router";
import { BottomNav } from "@/components/layout/BottomNav";
import { BriefingPage } from "@/features/briefing/BriefingPage";
import { CaseDetailPage } from "@/features/cases/CaseDetailPage";
import { CasesPage } from "@/features/cases/CasesPage";
import { hasOnboarded } from "@/features/onboarding/onboarding";
import { WelcomePage } from "@/features/onboarding/WelcomePage";
import { TasksPage } from "@/features/tasks/TasksPage";
import { TodayPage } from "@/features/today/TodayPage";
import { CapturePage } from "@/routes/CapturePage";
import { SettingsPage } from "@/routes/SettingsPage";

/** Full-screen flows (and Settings, reached from Today) hide the tab bar. */
const NO_NAV = ["/welcome", "/capture", "/settings"];

function RootLayout() {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  return (
    <>
      <Outlet />
      {!NO_NAV.includes(pathname) && <BottomNav />}
    </>
  );
}

const rootRoute = createRootRoute({ component: RootLayout });

const routes = [
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/",
    component: TodayPage,
    // First open goes through the welcome story; after that the diary opens straight away.
    beforeLoad: () => {
      if (!hasOnboarded()) throw redirect({ to: "/welcome" });
    },
  }),
  createRoute({ getParentRoute: () => rootRoute, path: "/welcome", component: WelcomePage }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/capture",
    component: CapturePage,
    // ?case=<id> when recording from a hearing row on Today: the case is already chosen.
    validateSearch: (search: Record<string, unknown>): { case?: string } =>
      typeof search.case === "string" ? { case: search.case } : {},
  }),
  createRoute({ getParentRoute: () => rootRoute, path: "/cases", component: CasesPage }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/cases/$caseId",
    component: CaseDetailPage,
  }),
  createRoute({ getParentRoute: () => rootRoute, path: "/tasks", component: TasksPage }),
  createRoute({ getParentRoute: () => rootRoute, path: "/briefing", component: BriefingPage }),
  createRoute({ getParentRoute: () => rootRoute, path: "/settings", component: SettingsPage }),
];

export const router = createRouter({ routeTree: rootRoute.addChildren(routes) });

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
