/**
 * Automates a full end-to-end screen recording walkthrough of Stockly Signal Radar.
 *
 * Purpose: Launch the local stack (if not already running), drive a scripted product demo
 * across Accounts, Filters, Run Scan modal, Run Logs, Evaluation, and Dark Theme, and save a video.
 * Inputs: --url, --out, --name, --width, --height, --no-server, --with-lookup, --run-eval, --slow-mo.
 * Outputs: Video file (<name>.webm, plus <name>.mp4 when system ffmpeg supports libx264) in --out.
 * Run: node scripts/record_demo_video.mjs
 */

import {
	copyFileSync,
	existsSync,
	mkdirSync,
	readdirSync,
	rmSync,
} from "node:fs";
import { join, resolve } from "node:path";
import { spawn, spawnSync } from "node:child_process";
import { createRequire } from "node:module";

const REPO_ROOT = resolve(import.meta.dirname, "..");
const IS_WIN = process.platform === "win32";

process.env.PLAYWRIGHT_BROWSERS_PATH =
	process.env.PLAYWRIGHT_BROWSERS_PATH ||
	resolve(REPO_ROOT, ".cache", "playwright");

const require = createRequire(import.meta.url);
const PW_MODULE_PATH = resolve(
	REPO_ROOT,
	".cache",
	"pw-runner",
	"node_modules",
	"playwright",
);

function parseArgs(argv) {
	const args = {
		url: "http://localhost:5173",
		apiHealthUrl: "http://127.0.0.1:8000/api/health",
		out: ".agent-local/output/recordings",
		name: "stockly-signal-radar-demo",
		width: 1440,
		height: 900,
		noServer: false,
		withLookup: false,
		runEval: false,
		slowMo: 40,
	};
	for (let i = 2; i < argv.length; i += 1) {
		const flag = argv[i];
		if (flag === "--url") args.url = argv[++i];
		else if (flag === "--out") args.out = argv[++i];
		else if (flag === "--name") args.name = argv[++i];
		else if (flag === "--width") args.width = Number(argv[++i]);
		else if (flag === "--height") args.height = Number(argv[++i]);
		else if (flag === "--no-server") args.noServer = true;
		else if (flag === "--with-lookup") args.withLookup = true;
		else if (flag === "--run-eval") args.runEval = true;
		else if (flag === "--slow-mo") args.slowMo = Number(argv[++i]);
	}
	return args;
}

function killTree(child) {
	if (!child || child.pid === undefined) return;
	if (IS_WIN) {
		spawnSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], {
			stdio: "ignore",
		});
	} else {
		child.kill("SIGTERM");
	}
}

async function isUrlReady(url) {
	try {
		const resp = await fetch(url);
		return resp.ok;
	} catch {
		return false;
	}
}

async function waitForUrl(url, timeoutMs = 60000) {
	const deadline = Date.now() + timeoutMs;
	while (Date.now() < deadline) {
		if (await isUrlReady(url)) return true;
		await new Promise((r) => setTimeout(r, 400));
	}
	return false;
}

function startDevServer() {
	return IS_WIN
		? spawn("cmd.exe", ["/d", "/s", "/c", "npm.cmd", "run", "dev:no-open"], {
				cwd: REPO_ROOT,
				stdio: ["ignore", "pipe", "pipe"],
			})
		: spawn("npm", ["run", "dev:no-open"], {
				cwd: REPO_ROOT,
				stdio: ["ignore", "pipe", "pipe"],
			});
}

function ensurePlaywrightInstalled() {
	if (existsSync(PW_MODULE_PATH)) return;
	console.log(
		"[record] Installing repo-local Playwright runner in .cache/pw-runner.",
	);
	const pwRunnerDir = resolve(REPO_ROOT, ".cache", "pw-runner");
	mkdirSync(pwRunnerDir, { recursive: true });
	const npmCmd = IS_WIN ? "cmd.exe" : "npm";
	const npmPrefixArgs = IS_WIN ? ["/d", "/s", "/c", "npm.cmd"] : [];
	const installRes = spawnSync(
		npmCmd,
		[...npmPrefixArgs, "install", "--no-save", "playwright"],
		{
			cwd: pwRunnerDir,
			env: {
				...process.env,
				npm_config_cache: resolve(REPO_ROOT, ".cache", "npm"),
			},
			stdio: "inherit",
		},
	);
	if (installRes.status !== 0) {
		throw new Error("Failed to install Playwright into .cache/pw-runner.");
	}
	const pwCli = resolve(
		pwRunnerDir,
		"node_modules",
		".bin",
		IS_WIN ? "playwright.cmd" : "playwright",
	);
	const browserRes = spawnSync(
		IS_WIN ? "cmd.exe" : pwCli,
		IS_WIN
			? ["/d", "/s", "/c", pwCli, "install", "chromium"]
			: ["install", "chromium"],
		{
			cwd: REPO_ROOT,
			env: process.env,
			stdio: "inherit",
		},
	);
	if (browserRes.status !== 0) {
		throw new Error("Failed to install Chromium into .cache/playwright.");
	}
}

async function moveAndClick(page, locator, pauseAfterMs = 900) {
	await locator.scrollIntoViewIfNeeded();
	const box = await locator.boundingBox();
	if (box) {
		const targetX = box.x + box.width / 2;
		const targetY = box.y + box.height / 2;
		await page.mouse.move(targetX, targetY, { steps: 18 });
		await page.waitForTimeout(180);
	}
	await locator.click();
	await page.waitForTimeout(pauseAfterMs);
}

async function smoothScroll(page, containerSelector, deltaY, steps = 10) {
	await page.evaluate(
		async ({ selector, totalY, count }) => {
			const el = selector ? document.querySelector(selector) : window;
			const stepY = totalY / count;
			for (let i = 0; i < count; i += 1) {
				if (el === window) {
					window.scrollBy(0, stepY);
				} else if (el) {
					el.scrollBy(0, stepY);
				}
				await new Promise((r) => setTimeout(r, 45));
			}
		},
		{ selector: containerSelector, totalY: deltaY, count: steps },
	);
}

function tryConvertMp4(webmPath, mp4Path) {
	const probe = spawnSync("ffmpeg", ["-version"], { stdio: "pipe" });
	if (probe.status !== 0) return false;
	const encodersOut = spawnSync("ffmpeg", ["-encoders"], { encoding: "utf8" });
	if (!encodersOut.stdout?.includes("libx264")) return false;
	const res = spawnSync(
		"ffmpeg",
		[
			"-y",
			"-i",
			webmPath,
			"-c:v",
			"libx264",
			"-pix_fmt",
			"yuv420p",
			"-movflags",
			"+faststart",
			mp4Path,
		],
		{ stdio: "inherit" },
	);
	return res.status === 0 && existsSync(mp4Path);
}

async function runWalkthrough(page, args) {
	await page.goto(args.url, { waitUntil: "networkidle" });
	await page.locator("h1.page-heading").waitFor({ state: "visible" });
	await page.evaluate(() => document.fonts.ready);
	await page.waitForTimeout(1400);

	// 1. Inspect top ranked accounts and score breakdown.
	const rows = page.locator("table.accounts-table tbody tr");
	const rowCount = await rows.count();
	if (rowCount > 0) {
		await moveAndClick(page, page.locator("button.breakdown-toggle"), 1100);
		await smoothScroll(page, null, 280, 12);
		await page.waitForTimeout(700);
		await moveAndClick(
			page,
			page.getByRole("button", { name: /Copy Angle/i }),
			900,
		);
		await smoothScroll(page, null, -280, 10);
		await page.waitForTimeout(500);
	}
	if (rowCount > 1) {
		await moveAndClick(page, rows.nth(1), 1200);
	}
	if (rowCount > 2) {
		await moveAndClick(page, rows.nth(2), 1100);
	}

	// 2. Demonstrate Tier filter and Search box.
	await moveAndClick(page, page.locator("#filter-tier"), 500);
	await moveAndClick(page, page.getByRole("option", { name: "Hot" }), 1100);
	await moveAndClick(page, page.locator("#filter-tier"), 400);
	await moveAndClick(
		page,
		page.getByRole("option", { name: "All Tiers" }),
		800,
	);

	const firstCompany =
		rowCount > 0
			? ((await rows.nth(0).locator("th").innerText()).split("\n")[0] ??
				"Saronic")
			: "Saronic";
	const searchInput = page.locator("#filter-search");
	await moveAndClick(page, searchInput, 300);
	await searchInput.pressSequentially(firstCompany.slice(0, 10), { delay: 55 });
	await page.waitForTimeout(1100);
	const clearBtn = page.getByRole("button", { name: "Clear Search Filter" });
	if (await clearBtn.isVisible()) {
		await moveAndClick(page, clearBtn, 900);
	}

	// 3. Demonstrate Run Scan and Single-Company Lookup modal.
	await moveAndClick(
		page,
		page.getByRole("button", { name: "Run Scan" }),
		1000,
	);
	await moveAndClick(
		page,
		page.getByRole("tab", { name: "Single-Company Lookup" }),
		700,
	);
	const lookupInput = page.locator("#lookup-target");
	await moveAndClick(page, lookupInput, 250);
	await lookupInput.pressSequentially("Saronic", { delay: 65 });
	await page.waitForTimeout(800);

	if (args.withLookup) {
		await moveAndClick(
			page,
			page.getByRole("button", { name: /Start Scan/i }),
			500,
		);
		await page
			.locator(".lookup-banner")
			.waitFor({ state: "visible", timeout: 45000 });
		await page.waitForTimeout(1600);
		const restoreBtn = page.getByRole("button", { name: "Restore Full List" });
		if (await restoreBtn.isVisible()) {
			await moveAndClick(page, restoreBtn, 900);
		}
	} else {
		await moveAndClick(page, page.getByRole("button", { name: "Cancel" }), 700);
	}

	// 4. Switch to Run Logs to highlight telemetry and classifier cost.
	await moveAndClick(
		page,
		page.getByRole("button", { name: "Run Logs" }),
		1500,
	);
	await smoothScroll(page, null, 240, 10);
	await page.waitForTimeout(900);
	await smoothScroll(page, null, -240, 10);

	// 5. Switch to Evaluation view.
	await moveAndClick(
		page,
		page.getByRole("button", { name: "Evaluation" }),
		1400,
	);
	if (args.runEval) {
		await moveAndClick(
			page,
			page.getByRole("button", { name: /Re-Run Evaluation/i }),
			500,
		);
		await page
			.getByRole("button", { name: /Re-Run Evaluation/i })
			.waitFor({ state: "visible", timeout: 60000 });
		await page.waitForTimeout(1000);
	}
	await smoothScroll(page, null, 320, 12);
	await page.waitForTimeout(900);
	await smoothScroll(page, null, -320, 10);

	// 6. Toggle Dark Theme and close on Accounts view.
	const themeBtn = page.getByRole("button", {
		name: /Switch to (Dark|Light) Theme/i,
	});
	await moveAndClick(page, themeBtn, 1100);
	await moveAndClick(
		page,
		page.getByRole("button", { name: "Accounts" }),
		1600,
	);
}

async function main() {
	const args = parseArgs(process.argv);
	ensurePlaywrightInstalled();

	const { chromium } = require(PW_MODULE_PATH);
	const outDir = resolve(REPO_ROOT, args.out);
	const rawVideoDir = resolve(REPO_ROOT, ".agent-local", "tmp", "video-raw");
	mkdirSync(outDir, { recursive: true });
	rmSync(rawVideoDir, { recursive: true, force: true });
	mkdirSync(rawVideoDir, { recursive: true });

	let devProc = null;
	const alreadyRunning =
		(await isUrlReady(args.apiHealthUrl)) && (await isUrlReady(args.url));

	if (!alreadyRunning) {
		if (args.noServer) {
			throw new Error(
				"Backend or frontend is not running and --no-server was set.",
			);
		}
		console.log("[record] Starting Signal Radar backend and frontend.");
		devProc = startDevServer();
		devProc.stdout.on("data", (d) => process.stdout.write(d));
		devProc.stderr.on("data", (d) => process.stderr.write(d));
		const apiReady = await waitForUrl(args.apiHealthUrl);
		const webReady = await waitForUrl(args.url);
		if (!apiReady || !webReady) {
			killTree(devProc);
			throw new Error("Timed out waiting for Signal Radar dev servers.");
		}
	}

	const browser = await chromium.launch({
		headless: true,
		slowMo: args.slowMo,
	});
	const consoleErrors = [];
	let recordedVideoPath = "";

	try {
		const context = await browser.newContext({
			viewport: { width: args.width, height: args.height },
			deviceScaleFactor: 1,
			colorScheme: "light",
			recordVideo: {
				dir: rawVideoDir,
				size: { width: args.width, height: args.height },
			},
		});
		const page = await context.newPage();
		page.on("console", (msg) => {
			if (msg.type() === "error") consoleErrors.push(msg.text());
		});
		page.on("pageerror", (err) => {
			consoleErrors.push(err.message);
		});

		await page.addInitScript(() => {
			try {
				localStorage.setItem("color-scheme", "light");
			} catch {
				// Ignore storage access failure.
			}
			window.addEventListener("DOMContentLoaded", () => {
				const dot = document.createElement("div");
				dot.id = "demo-cursor-ring";
				Object.assign(dot.style, {
					position: "fixed",
					width: "18px",
					height: "18px",
					borderRadius: "9999px",
					border: "2px solid #2563eb",
					background: "rgba(37, 99, 235, 0.18)",
					pointerEvents: "none",
					zIndex: "2147483647",
					transform: "translate(-50%, -50%)",
					transition: "transform 120ms ease, background 120ms ease",
					left: "-40px",
					top: "-40px",
				});
				document.body.appendChild(dot);
				window.addEventListener("mousemove", (e) => {
					dot.style.left = `${e.clientX}px`;
					dot.style.top = `${e.clientY}px`;
				});
				window.addEventListener("mousedown", () => {
					dot.style.transform = "translate(-50%, -50%) scale(0.75)";
					dot.style.background = "rgba(37, 99, 235, 0.42)";
				});
				window.addEventListener("mouseup", () => {
					dot.style.transform = "translate(-50%, -50%) scale(1)";
					dot.style.background = "rgba(37, 99, 235, 0.18)";
				});
			});
		});

		const videoHandle = page.video();
		console.log("[record] Recording automated product walkthrough.");
		await runWalkthrough(page, args);
		await context.close();
		if (videoHandle) {
			recordedVideoPath = await videoHandle.path();
		}
	} finally {
		await browser.close();
		if (devProc) killTree(devProc);
	}

	if (!recordedVideoPath || !existsSync(recordedVideoPath)) {
		const files = readdirSync(rawVideoDir).filter((f) => f.endsWith(".webm"));
		if (files.length === 0) {
			throw new Error("Playwright did not produce a recorded video file.");
		}
		recordedVideoPath = join(rawVideoDir, files[0]);
	}

	const finalWebm = join(outDir, `${args.name}.webm`);
	copyFileSync(recordedVideoPath, finalWebm);
	rmSync(rawVideoDir, { recursive: true, force: true });
	console.log(`[record] Saved WebM recording to ${finalWebm}`);

	const finalMp4 = join(outDir, `${args.name}.mp4`);
	if (tryConvertMp4(finalWebm, finalMp4)) {
		console.log(`[record] Converted MP4 recording to ${finalMp4}`);
	}

	if (consoleErrors.length > 0) {
		console.error("Console errors observed during recording:", consoleErrors);
		process.exitCode = 1;
	}
}

main().catch((err) => {
	console.error(err);
	process.exit(1);
});
