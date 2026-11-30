import {
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  redirect,
  useRouterState,
} from "@tanstack/react-router";
import { BottomNav } from "@/components/layout/BottomNav";
import { UpdateToast } from "@/components/layout/UpdateToast";
import { BriefingPage } from "@/features/briefing/BriefingPage";
import { CaseDetailPage } from "@/features/cases/CaseDetailPage";
import { CasesPage } from "@/features/cases/CasesPage";
import { hasOnboarded } from "@/features/onboarding/onboarding";
import { WelcomePage } from "@/features/onboarding/WelcomePage";
import { TasksPage } from "@/features/tasks/TasksPage";
import { TodayPage } from "@/features/today/TodayPage";
import { useCapabilities } from "@/lib/api/queries";
import { CapturePage } from "@/routes/CapturePage";
import { SettingsPage } from "@/routes/SettingsPage";

/** Full-screen flows (and Settings, reached from Today) hide the tab bar. */
const NO_NAV = ["/welcome", "/capture", "/settings"];

function RootLayout() {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  useCapabilities(); // fetched on any screen, so it's ready before the mic is tapped
  return (
    <>
      <Outlet />
      {!NO_NAV.includes(pathname) && <BottomNav />}
      {/* Never offered mid-capture: updating reloads the page, which can drop the mic. */}
      {pathname !== "/capture" && <UpdateToast />}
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
    // ?outbox=<id> to check an update that was kept on the phone while offline.
    validateSearch: (search: Record<string, unknown>): { case?: string; outbox?: string } => ({
      ...(typeof search.case === "string" ? { case: search.case } : {}),
      ...(typeof search.outbox === "string" ? { outbox: search.outbox } : {}),
    }),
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
