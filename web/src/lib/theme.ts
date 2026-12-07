/**
 * Theme: "dark" | "light". Follows prefers-color-scheme until the user picks one with the
 * toggle (stored in localStorage). index.html applies it before first paint (no flash).
 */
import { useSyncExternalStore } from "react";

export type Theme = "dark" | "light";
const KEY = "engram.theme";
const EVENT = "engram:theme";

function system(): Theme {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

export function storedTheme(): Theme | null {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : null;
  } catch {
    return null;
  }
}

export function currentTheme(): Theme {
  if (typeof document === "undefined") return "dark";
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

function apply(t: Theme) {
  document.documentElement.dataset.theme = t;
  window.dispatchEvent(new Event(EVENT));
}

export function setTheme(t: Theme) {
  try {
    localStorage.setItem(KEY, t);
  } catch {
    /* private mode: still switch for this page */
  }
  apply(t);
}

let watching = false;
function watchSystem() {
  if (watching || typeof window === "undefined" || !window.matchMedia) return;
  watching = true;
  window.matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => {
    if (!storedTheme()) apply(system());
  });
}

function subscribe(cb: () => void) {
  watchSystem();
  window.addEventListener(EVENT, cb);
  return () => window.removeEventListener(EVENT, cb);
}

export function useTheme(): [Theme, (t: Theme) => void] {
  const t = useSyncExternalStore(subscribe, currentTheme, () => "dark" as Theme);
  return [t, setTheme];
}
