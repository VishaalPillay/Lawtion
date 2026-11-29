import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FieldStatusBadge } from "./FieldStatusBadge";

describe("FieldStatusBadge", () => {
  it("marks missing fields in red with a word, so they are never silently accepted", () => {
    render(<FieldStatusBadge status="missing" />);
    expect(screen.getByText("Missing")).toHaveClass("text-danger");
  });

  it("marks inferred values amber and asks the lawyer to check them", () => {
    render(<FieldStatusBadge status="inferred" label="Year assumed" />);
    expect(screen.getByText("Year assumed")).toHaveClass("text-caution");
  });

  it("adds no noise to confirmed values", () => {
    const { container } = render(<FieldStatusBadge status="ok" />);
    expect(container).toBeEmptyDOMElement();
  });
});
