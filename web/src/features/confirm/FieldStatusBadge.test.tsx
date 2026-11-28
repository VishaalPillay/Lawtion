import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FieldStatusBadge } from "./FieldStatusBadge";

describe("FieldStatusBadge", () => {
  it("marks missing fields in red so they are never silently accepted", () => {
    render(<FieldStatusBadge status="missing" />);
    expect(screen.getByText("missing")).toHaveClass("text-danger-600");
  });
});
