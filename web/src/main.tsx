import { StrictMode, Suspense, lazy } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { MotionConfig } from "framer-motion";
import "./styles/theme.css";
import { Landing } from "./landing/Landing";
import { NotFound } from "./landing/NotFound";
import { OgCard } from "./landing/OgCard";
import { Loading } from "./components/ui";

// The app (graph, editor, markdown) is code-split so the landing page stays light.
const AppShell = lazy(() => import("./app/AppShell"));

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route
            path="/app/*"
            element={
              <Suspense fallback={<div className="h-full bg-deep"><Loading label="Opening Engram" /></div>}>
                <AppShell />
              </Suspense>
            }
          />
          <Route path="/og" element={<OgCard />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </MotionConfig>
  </StrictMode>,
);
