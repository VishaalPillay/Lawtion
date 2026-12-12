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
  await screen.findByRole("heading", { name: "your tasks." });
}

/** The plain count under the heading. */
const summary = () =>
  screen.getByText(
    (_, el) => el?.tagName === "P" && /for you and your clients/.test(el.textContent ?? ""),
  );

describe("Tasks", () => {
  it("counts each side's tasks in plain words and opens on yours", async () => {
    await renderTasks();
    expect(summary()).toHaveTextContent(
      "3 tasks for you and your clients. 1 task waiting on the other side.",
    );
    expect(screen.queryByText(/whose court/i)).not.toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Your side" })).toBeChecked();
    expect(screen.getAllByRole("checkbox")).toHaveLength(3);
    expect(screen.getByRole("region", { name: "Ramesh vs Suresh" })).toBeInTheDocument();
  });

  it("shows the opposite party's tasks under the other side, and done ones apart", async () => {
    await renderTasks();
    fireEvent.click(screen.getByRole("radio", { name: "Other side" }));
    expect(
      screen.getByRole("checkbox", { name: /File the counter affidavit/ }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("checkbox")).toHaveLength(1);
    fireEvent.click(screen.getByRole("radio", { name: "Done" }));
    expect(screen.getByRole("checkbox", { name: /allotment letter/ })).toBeChecked();
  });

  it("keeps a tick in place, and undoes it", async () => {
    await renderTasks();
    const ramesh = screen.getByRole("region", { name: "Ramesh vs Suresh" });
    const box = within(ramesh).getByRole("checkbox", { name: /Bring the rent receipts/ });
    fireEvent.click(box);
    expect(box).toBeChecked();
    expect(summary()).toHaveTextContent(/^2 tasks for you and your clients/);
    expect(screen.getByText("Done.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(summary()).toHaveTextContent(/^3 tasks for you and your clients/);
    expect(screen.getByRole("checkbox", { name: /Bring the rent receipts/ })).not.toBeChecked();
  });
});
