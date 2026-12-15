// Screenshots of A.I.D.E pages, phone and desktop, dark and light themes,
// with what a person would not see in the picture: console errors, failed
// requests, and a page wider than the screen (horizontal scrolling).
//
//   node scripts/dev/screenshots.mjs [--base URL] [--out DIR] [--only mobile|desktop]
//                                    [--theme dark|light] PATH...
//
//   node scripts/dev/screenshots.mjs /lines /faction/1
//   AIDE_TOKEN=<jwt> node scripts/dev/screenshots.mjs /offers   (pages behind login)
//
// --base defaults to the Vite dev server (http://localhost:5173, compose.yaml);
// the backend alone serves the built site on http://localhost:8000.
// Prints one JSON report on stdout: a file and the findings per screenshot.
//
// Playwright is not a dependency of the project. Once, in frontend/:
//   npm install --no-save playwright && npx playwright install chromium

import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "../..");

function loadPlaywright() {
    // frontend/node_modules first, then a global install (NODE_PATH).
    try {
        return createRequire(join(root, "frontend/package.json"))("playwright");
    } catch {
        console.error(
            "Playwright is missing. In frontend/: npm install --no-save playwright && npx playwright install chromium",
        );
        process.exit(2);
    }
}

const VIEWPORTS = {
    mobile: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true },
    desktop: { viewport: { width: 1440, height: 900 } },
};

function parseArgs(argv) {
    const args = { base: "http://localhost:5173", out: join(tmpdir(), "aide-screenshots"), paths: [] };
    for (let i = 0; i < argv.length; i++) {
        const a = argv[i];
        if (a === "--base") args.base = argv[++i];
        else if (a === "--out") args.out = argv[++i];
        else if (a === "--only") args.only = argv[++i];
        else if (a === "--theme") args.theme = argv[++i];
        else if (a.startsWith("/")) args.paths.push(a);
        else {
            console.error(`Unknown argument: ${a} (a page path starts with /)`);
            process.exit(2);
        }
    }
    if (args.paths.length === 0) args.paths.push("/");
    return args;
}

async function shoot(browser, args, path, device, theme) {
    const context = await browser.newContext({ ...VIEWPORTS[device], deviceScaleFactor: 1 });
    const token = process.env.AIDE_TOKEN;
    // Before any script of the page: the theme (utils/theme.ts) and the
    // login (utils/authprovider.tsx keeps the token in sessionStorage).
    await context.addInitScript(
        ([theme, token]) => {
            localStorage.setItem("theme", theme);
            if (token) sessionStorage.setItem("token", token);
        },
        [theme, token ?? ""],
    );
    const page = await context.newPage();
    const findings = [];
    page.on("console", (m) => {
        // Failed requests are already reported by the response handler.
        if (m.type() === "error" && !m.text().startsWith("Failed to load resource"))
            findings.push(`console: ${m.text()}`);
    });
    page.on("pageerror", (e) => findings.push(`page error: ${e.message}`));
    page.on("response", (r) => {
        if (r.status() >= 400) findings.push(`HTTP ${r.status()} ${new URL(r.url()).pathname}`);
    });

    let status = null;
    try {
        const response = await page.goto(new URL(path, args.base).href, { waitUntil: "networkidle", timeout: 30000 });
        status = response?.status() ?? null;
    } catch (e) {
        findings.push(`navigation: ${e.message.split("\n")[0]}`);
    }
    const layout = await page
        .evaluate(() => ({
            finalPath: location.pathname,
            overflow: document.documentElement.scrollWidth - window.innerWidth,
        }))
        .catch(() => ({ finalPath: null, overflow: 0 }));
    if (layout.overflow > 1) findings.push(`page ${layout.overflow}px wider than the screen (horizontal scroll)`);
    if (layout.finalPath && layout.finalPath !== path) findings.push(`redirected to ${layout.finalPath}`);

    const name = `${path.replace(/^\//, "").replace(/[^\w-]+/g, "_") || "home"}-${device}-${theme}.png`;
    const file = join(args.out, name);
    await page.screenshot({ path: file, fullPage: true }).catch((e) => findings.push(`screenshot: ${e.message}`));
    await context.close();
    return { path, device, theme, status, file, findings: [...new Set(findings)] };
}

async function main() {
    const args = parseArgs(process.argv.slice(2));
    const { chromium } = loadPlaywright();
    mkdirSync(args.out, { recursive: true });
    const devices = args.only ? [args.only] : ["mobile", "desktop"];
    const themes = args.theme ? [args.theme] : ["dark", "light"];
    const browser = await chromium.launch();
    const shots = [];
    try {
        for (const path of args.paths)
            for (const device of devices)
                for (const theme of themes) shots.push(await shoot(browser, args, path, device, theme));
    } finally {
        await browser.close();
    }
    console.log(JSON.stringify({ base: args.base, out: args.out, shots }, null, 2));
}

main();
