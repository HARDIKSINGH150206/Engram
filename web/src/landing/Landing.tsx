import { useEffect, useState } from "react";
import { loadSnapshot } from "../lib/data";
import type { Snapshot } from "../lib/types";
import { Features, TechStrip } from "./Features";
import { Benchmarks } from "./Benchmarks";
import { DemoBlock } from "./DemoBlock";
import { FinalCta, Footer } from "./Footer";
import { Hero } from "./Hero";
import { HowItWorks } from "./HowItWorks";
import { Nav } from "./Nav";

export function Landing() {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  useEffect(() => {
    document.title = "Engram · Local graph memory for AI agents";
    let alive = true;
    // after first paint: the hero text renders without waiting for data
    const id = requestAnimationFrame(() => {
      loadSnapshot()
        .then((s) => alive && setSnap(s))
        .catch(() => undefined);
    });
    return () => {
      alive = false;
      cancelAnimationFrame(id);
    };
  }, []);
  return (
    <div className="min-h-full bg-deep">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[100] focus:rounded-control focus:bg-accent focus:px-3 focus:py-2 focus:text-accent-ink">
        Skip to content
      </a>
      <Nav />
      <main id="main">
        <Hero snap={snap} />
        <TechStrip />
        <Features />
        <HowItWorks />
        <DemoBlock snap={snap} />
        <Benchmarks />
        <FinalCta />
      </main>
      <Footer />
    </div>
  );
}
