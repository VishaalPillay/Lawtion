import {
  createMemoryHistory,
  createRootRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { demoDiary } from "@/features/diary/diary";
import { TasksView } from "./TasksPage";

const NOW = new Date(2026, 10, 29, 19, 30);

/** Holds the diary the way the query cache does, so ticks stick. */
function Harness() {
  const [diary, setDiary] = useState(() => demoDiary(NOW));
  return (
    <TasksView
      diary={diary}
      onToggleTask={(id) =>
        setDiary((d) => ({
          ...d,
          tasks: d.tasks.map((t) => (t.id === id ? { ...t, done: !t.done } : t)),
        }))
      }
    />
  );
}

async function renderTasks() {
  const router = createRouter({
    routeTree: createRootRoute({ component: Harness }),
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  render(<RouterProvider router={router} />);
  await screen.findByRole("heading", { name: "Whose court is the ball in?" });
}

const scale = () => screen.getByRole("region", { name: "Open tasks by whose court" });

describe("Tasks", () => {
  it("weighs your court against theirs and opens on yours", async () => {
    await renderTasks();
    expect(within(scale()).getByText("03")).toBeInTheDocument();
    expect(within(scale()).getByText("01")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Your court" })).toBeChecked();
    expect(screen.getAllByRole("checkbox")).toHaveLength(3);
    expect(screen.getByRole("region", { name: "Ramesh vs Suresh" })).toBeInTheDocument();
  });

  it("shows the opposite party's tasks under their court, and done ones apart", async () => {
    await renderTasks();
    fireEvent.click(screen.getByRole("radio", { name: "Their court" }));
    expect(
      screen.getByRole("checkbox", { name: /File the counter affidavit/ }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("checkbox")).toHaveLength(1);
    fireEvent.click(screen.getByRole("radio", { name: "Done" }));
    expect(screen.getByRole("checkbox", { name: /allotment letter/ })).toBeChecked();
  });

  it("sustains a tick in place, and overrules it", async () => {
    await renderTasks();
    const ramesh = screen.getByRole("region", { name: "Ramesh vs Suresh" });
    const box = within(ramesh).getByRole("checkbox", { name: /Bring the rent receipts/ });
    fireEvent.click(box);
    expect(box).toBeChecked();
    expect(within(scale()).getByText("02")).toBeInTheDocument();
    expect(screen.getByText("Sustained.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Overrule" }));
    expect(within(scale()).getByText("03")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /Bring the rent receipts/ })).not.toBeChecked();
  });
});
