// Render the /og route (dark theme) and save it as public/og.png (1200×630 Open Graph image).
//   npm run dev   then   npm run og
import { chromium } from "@playwright/test";
import { resolve } from "node:path";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:5173";
const browser = await chromium.launch({ channel: "chrome" });
const ctx = await browser.newContext({ viewport: { width: 1200, height: 630 }, colorScheme: "dark", reducedMotion: "reduce" });
await ctx.addInitScript(() => localStorage.setItem("engram.theme", "dark"));
const page = await ctx.newPage();
await page.goto(`${BASE}/og`, { waitUntil: "networkidle" });
await page.evaluate(() => document.fonts.ready);
await page.screenshot({ path: resolve(import.meta.dirname, "../public/og.png"), clip: { x: 0, y: 0, width: 1200, height: 630 } });
await browser.close();
console.log("wrote public/og.png");
