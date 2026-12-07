import { render, screen } from "@testing-library/react";
import { Benchmarks } from "../Benchmarks";
import { HEADLINE } from "../content";

beforeAll(() => {
  // framer-motion whileInView needs IntersectionObserver
  class IO {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  (globalThis as unknown as { IntersectionObserver: unknown }).IntersectionObserver = IO;
});

it("shows the three real headline accuracies and states the limits", () => {
  render(<Benchmarks />);
  // each value is written on its bar and in the table next to it
  for (const r of HEADLINE) expect(screen.getAllByText(r.acc.toFixed(1))).toHaveLength(2);
  expect(screen.getByText(/The 90% target is not met/)).toBeInTheDocument();
  expect(screen.getByText("83%")).toBeInTheDocument();
  expect(screen.getByText("25%")).toBeInTheDocument();
});
