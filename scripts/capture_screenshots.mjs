/**
 * Captures viewport-only UI screenshots across widths and light/dark themes.
 *
 * Purpose: Verify responsive layout, hierarchy, and theme contrast and update docs/screenshots/.
 * Inputs: --url, --out, --widths (comma list), --themes (comma list), --full (optional for review), --blur (optional for review).
 * Outputs: PNG screenshots named <screen>-<width>px-<theme>.png.
 * Run: node scripts/capture_screenshots.mjs --url http://localhost:5173 --out docs/screenshots
 */

import { mkdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { createRequire } from "node:module";

process.env.PLAYWRIGHT_BROWSERS_PATH =
	process.env.PLAYWRIGHT_BROWSERS_PATH ||
	resolve(import.meta.dirname, "..", ".cache", "playwright");

const require = createRequire(import.meta.url);
const { chromium } = require(
	resolve(
		import.meta.dirname,
		"..",
		".cache",
		"pw-runner",
		"node_modules",
		"playwright",
	),
);

const VIEWPORTS = {
	375: { width: 375, height: 812 },
	768: { width: 768, height: 1024 },
	1440: { width: 1440, height: 900 },
};

function parseArgs(argv) {
	const args = {
		url: "http://localhost:5173",
		out: "docs/screenshots",
		widths: [375, 768, 1440],
		themes: ["light", "dark"],
		screens: ["accounts", "logs", "evaluation"],
		full: false,
		blur: false,
	};
	for (let i = 2; i < argv.length; i += 1) {
		const flag = argv[i];
		if (flag === "--url") args.url = argv[++i];
		else if (flag === "--out") args.out = argv[++i];
		else if (flag === "--widths")
			args.widths = argv[++i].split(",").map(Number);
		else if (flag === "--themes") args.themes = argv[++i].split(",");
		else if (flag === "--screens") args.screens = argv[++i].split(",");
		else if (flag === "--full") args.full = true;
		else if (flag === "--blur") args.blur = true;
	}
	return args;
}

async function main() {
	const args = parseArgs(process.argv);
	const outDir = resolve(process.cwd(), args.out);
	mkdirSync(outDir, { recursive: true });

	const browser = await chromium.launch({ headless: true });
	const consoleErrors = [];

	try {
		// Warm up Vite dev server so dependency pre-bundling finishes before captures.
		const warmupCtx = await browser.newContext();
		const warmupPage = await warmupCtx.newPage();
		await warmupPage.goto(args.url, { waitUntil: "networkidle" });
		await warmupPage.locator("h1.page-heading").waitFor({ state: "visible" });
		await warmupCtx.close();

		for (const theme of args.themes) {
			for (const width of args.widths) {
				const vp = VIEWPORTS[width] ?? { width, height: 900 };
				const context = await browser.newContext({
					viewport: vp,
					deviceScaleFactor: 2,
					colorScheme: theme,
				});
				const page = await context.newPage();
				page.on("console", (msg) => {
					if (msg.type() === "error")
						consoleErrors.push(`${theme}/${width}: ${msg.text()}`);
				});
				page.on("pageerror", (err) => {
					consoleErrors.push(`${theme}/${width}: ${err.message}`);
				});

				await page.addInitScript((chosenTheme) => {
					try {
						localStorage.setItem("color-scheme", chosenTheme);
					} catch {
						// Ignore storage block
					}
				}, theme);

				await page.goto(args.url, { waitUntil: "networkidle" });
				await page.locator("h1.page-heading").waitFor({ state: "visible" });
				await page.evaluate(() => document.fonts.ready);
				await page.waitForTimeout(350);
				if (args.blur) {
					await page.evaluate(() => {
						document.body.style.filter = "blur(6px)";
					});
				}

				const tabLabels = {
					accounts: "Accounts",
					logs: "Run Logs",
					evaluation: "Evaluation",
				};

				for (const screen of args.screens) {
					const label = tabLabels[screen];
					if (label) {
						await page.getByRole("button", { name: label }).click();
						await page.waitForTimeout(250);
					}
					const overflowX = await page.evaluate(
						() => document.documentElement.scrollWidth > window.innerWidth,
					);
					if (overflowX) {
						console.warn(
							`[warn] Horizontal overflow detected on ${screen} ${width}px ${theme}.`,
						);
					}
					const filePath = join(outDir, `${screen}-${width}px-${theme}.png`);
					await page.screenshot({ path: filePath, fullPage: args.full });
					console.log(`Saved ${filePath}`);
				}

				await context.close();
			}
		}
	} finally {
		await browser.close();
	}

	if (consoleErrors.length > 0) {
		console.error("Console errors observed:", consoleErrors);
		process.exitCode = 1;
	}
}

main().catch((err) => {
	console.error(err);
	process.exit(1);
});
