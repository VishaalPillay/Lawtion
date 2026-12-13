import {
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  redirect,
  useRouterState,
} from "@tanstack/react-router";
import { useLayoutEffect } from "react";
import { BottomNav } from "@/components/layout/BottomNav";
import { DesktopRails } from "@/components/layout/DesktopRails";
import { UpdateToast } from "@/components/layout/UpdateToast";
import { BriefingPage } from "@/features/briefing/BriefingPage";
import { CaseDetailPage } from "@/features/cases/CaseDetailPage";
import { CasesPage } from "@/features/cases/CasesPage";
import { useFlight } from "@/features/onboarding/flight";
import { hasOnboarded } from "@/features/onboarding/onboarding";
import { WelcomeScreen } from "@/features/onboarding/WelcomePage";
import { TasksPage } from "@/features/tasks/TasksPage";
import { TodayPage } from "@/features/today/TodayPage";
import { useCapabilities } from "@/lib/api/queries";
import { scrollToTop, useSmoothScroll } from "@/lib/smoothScroll";
import { CapturePage } from "@/routes/CapturePage";
import { SettingsPage } from "@/routes/SettingsPage";

/** Full-screen flows (and Settings, reached from Today) hide the tab bar. */
const NO_NAV = ["/welcome", "/capture", "/settings"];

function RootLayout() {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const flying = useFlight((s) => s.phase !== "none");
  useCapabilities(); // fetched on any screen, so it's ready before the mic is tapped
  useSmoothScroll();
  // Each screen opens at its top (Lenis keeps its own position, so tell it too).
  useLayoutEffect(() => {
    if (pathname) scrollToTop();
  }, [pathname]);
  return (
    <>
      {pathname !== "/welcome" && <DesktopRails />}
      <div className="md:relative md:z-10 md:mx-auto md:min-h-svh md:max-w-md md:border-x md:border-line md:bg-ground">
        <Outlet />
      </div>
      {!NO_NAV.includes(pathname) && <BottomNav />}
      {/* Stays over Today until its mic has flown past, so it isn't part of the route. */}
      {(pathname === "/welcome" || flying) && <WelcomeScreen />}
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
    // First open goes through the welcome screen; after that the diary opens straight away.
    beforeLoad: () => {
      if (!hasOnboarded()) throw redirect({ to: "/welcome" });
    },
  }),
  createRoute({ getParentRoute: () => rootRoute, path: "/welcome", component: () => null }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/capture",
    component: CapturePage,
    // ?case=<id> when recording from a hearing row on Today: the case is already chosen.
    // ?outbox=<id> to check an update that was kept on the phone while offline.
    // ?listen=true from the tab bar's mic: Capture opens already listening, no second tap.
    validateSearch: (
      search: Record<string, unknown>,
    ): { case?: string; outbox?: string; listen?: boolean } => ({
      ...(typeof search.case === "string" ? { case: search.case } : {}),
      ...(typeof search.outbox === "string" ? { outbox: search.outbox } : {}),
      ...(search.listen === true || search.listen === "true" ? { listen: true } : {}),
    }),
  }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/cases",
    component: CasesPage,
    // ?filed=<id>: a case just filed from the mic, which lands on top of the shelf.
    validateSearch: (search: Record<string, unknown>): { filed?: string } =>
      typeof search.filed === "string" && search.filed ? { filed: search.filed } : {},
  }),
  createRoute({
    getParentRoute: () => rootRoute,
    path: "/cases/$caseId",
    component: CaseDetailPage,
    // ?remind=<hearing id>: opened from the 7 pm push, straight to that fee's reminder.
    validateSearch: (search: Record<string, unknown>): { remind?: string } =>
      typeof search.remind === "string" && search.remind ? { remind: search.remind } : {},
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
