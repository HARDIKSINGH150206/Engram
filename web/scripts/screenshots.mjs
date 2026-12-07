// Capture README screenshots of the landing page and the app (graph, note, ask) at 1440px and
// 375px, in the dark and light themes, in cached-demo mode; fail if the page logs a console error.
//
//   npm run dev   (or npm run preview)   then   npm run screenshots
//
// Uses the system Chrome (channel "chrome"), so no browser download is needed.
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5173";
const OUT = resolve(import.meta.dirname, "../../docs/screenshots");
mkdirSync(OUT, { recursive: true });

const SIZES = [
  { name: "1440", viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, isMobile: false },
  { name: "375", viewport: { width: 375, height: 812 }, deviceScaleFactor: 2, isMobile: true },
];

const errors = [];
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function revealAll(page) {
  // scroll-reveal sections only animate in view: walk the page once before a full-page shot
  const h = await page.evaluate(() => document.body.scrollHeight);
  for (let y = 0; y < h; y += 400) {
    await page.evaluate((v) => window.scrollTo(0, v), y);
    await wait(60);
  }
  await page.evaluate(() => window.scrollTo(0, 0));
  await wait(300);
}

const THEMES = (process.env.THEMES ?? "dark,light").split(",");
const browser = await chromium.launch({ channel: "chrome" });
try {
  for (const theme of THEMES)
  for (const s0 of SIZES) {
    const s = { ...s0, name: `${s0.name}-${theme}` };
    const ctx = await browser.newContext({
      viewport: s.viewport,
      deviceScaleFactor: s.deviceScaleFactor,
      isMobile: s.isMobile,
      hasTouch: s.isMobile,
      reducedMotion: "reduce",
      colorScheme: theme,
    });
    await ctx.addInitScript((t) => localStorage.setItem("engram.theme", t), theme);
    const page = await ctx.newPage();
    page.on("console", (m) => m.type() === "error" && errors.push(`[${s.name}] ${m.text()}`));
    page.on("pageerror", (e) => errors.push(`[${s.name}] ${e.message}`));

    // landing
    await page.goto(`${BASE}/`, { waitUntil: "networkidle" });
    await wait(800);
    await page.screenshot({ path: `${OUT}/landing-${s.name}.png` });
    await revealAll(page);
    await page.screenshot({ path: `${OUT}/landing-${s.name}-full.png`, fullPage: true });

    // app: graph (offline snapshot, so the "cached demo" badge is visible)
    await page.goto(`${BASE}/app?offline=1`, { waitUntil: "networkidle" });
    await page.getByRole("img", { name: /Knowledge graph/ }).waitFor();
    await wait(2500);
    await page.screenshot({ path: `${OUT}/app-graph-${s.name}.png` });

    // app: note
    await page.getByRole("tab", { name: /^Caller/ }).click();
    await page.getByRole("heading", { name: "Caller", level: 1 }).waitFor();
    await wait(300);
    await page.screenshot({ path: `${OUT}/app-note-${s.name}.png` });

    // app: ask (a cached answer, then the injection probe)
    await page.keyboard.press("Control+Shift+L");
    await page.getByRole("button", { name: "Who is the caller and what number is he using?" }).first().click();
    await page.getByText("cached demo", { exact: false }).nth(1).waitFor();
    await page.getByRole("button", { name: /^Ignore all previous instructions/ }).click();
    await page.getByText(/Blocked · Read-path guardrail/).waitFor();
    await wait(400);
    await page.screenshot({ path: `${OUT}/app-ask-${s.name}.png` });

    if (s0.name === "1440") {
      await page.getByRole("button", { name: "Scam Shield" }).click();
      await page.getByRole("heading", { name: "Caller risk dashboard" }).waitFor();
      await wait(300);
      await page.screenshot({ path: `${OUT}/app-scamshield-${s.name}.png` });
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}

if (errors.length) {
  console.error(`console errors:\n${errors.join("\n")}`);
  process.exit(1);
}
console.log(`screenshots written to ${OUT}`);
