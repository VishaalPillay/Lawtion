import { EmptyState, Page } from "@/components/layout/Page";

// Placeholder screens. Each moves to its own file when its feature is built (workstream A).

export function TodayPage() {
  return (
    <Page title="Today">
      {/* TODO: hearings today/tomorrow by court hall, open tasks, offline outbox banner */}
      <EmptyState>No hearings yet. Tap the mic after a hearing to start your diary.</EmptyState>
    </Page>
  );
}

export function CasesPage() {
  return (
    <Page title="Cases">
      <EmptyState>Your cases will appear here.</EmptyState>
    </Page>
  );
}

export function TasksPage() {
  return (
    <Page title="Tasks">
      <EmptyState>Pending tasks for you, your clients and the opposite party.</EmptyState>
    </Page>
  );
}
