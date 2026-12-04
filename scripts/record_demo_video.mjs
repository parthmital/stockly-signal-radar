/**
 * Automates an end-to-end H.264 MP4 screen recording walkthrough of Stockly Signal Radar.
 *
 * Purpose: Launch the local stack (if not already running), record lossless PNG compositor
 * frames across every required GTM capability, and encode a Rec.709 H.264 MP4 video.
 * Inputs: --url, --out, --name, --width, --height, --no-server, --slow-mo.
 * Outputs: Standard H.264 MP4 (<name>.mp4) in --out.
 * Run: node scripts/record_demo_video.mjs
 */

import {
	existsSync,
	mkdirSync,
	rmSync,
	writeFileSync,
} from "node:fs";
import { join, resolve } from "node:path";
import { spawn, spawnSync } from "node:child_process";
import { createRequire } from "node:module";

const REPO_ROOT = resolve(import.meta.dirname, "..");
const IS_WIN = process.platform === "win32";
const VENV_PYTHON = IS_WIN
	? join(REPO_ROOT, ".venv", "Scripts", "python.exe")
	: join(REPO_ROOT, ".venv", "bin", "python");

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
		slowMo: 25,
	};
	for (let i = 2; i < argv.length; i += 1) {
		const flag = argv[i];
		if (flag === "--url") args.url = argv[++i];
		else if (flag === "--out") args.out = argv[++i];
		else if (flag === "--name") args.name = argv[++i];
		else if (flag === "--width") args.width = Number(argv[++i]);
		else if (flag === "--height") args.height = Number(argv[++i]);
		else if (flag === "--no-server") args.noServer = true;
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

function hasLibx264(ffmpegExe) {
	const res = spawnSync(ffmpegExe, ["-encoders"], { encoding: "utf8" });
	return res.status === 0 && Boolean(res.stdout?.includes("libx264"));
}

function findH264Ffmpeg() {
	if (hasLibx264("ffmpeg")) {
		return "ffmpeg";
	}
	if (existsSync(VENV_PYTHON)) {
		const pyRes = spawnSync(
			VENV_PYTHON,
			["-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
			{ encoding: "utf8" },
		);
		const bundledExe = pyRes.stdout?.trim();
		if (pyRes.status === 0 && bundledExe && existsSync(bundledExe) && hasLibx264(bundledExe)) {
			return bundledExe;
		}
	}
	throw new Error(
		"No FFmpeg binary with libx264 found. Install imageio-ffmpeg in .venv or FFmpeg on PATH.",
	);
}

class LosslessFrameRecorder {
	constructor(context, framesDir, width, height) {
		this.context = context;
		this.framesDir = framesDir;
		this.width = width;
		this.height = height;
		this.frames = [];
		this.frameIndex = 0;
		this.activeCdp = null;
		this.activeHandler = null;
		this.stopped = false;
	}

	_saveFrame(buffer) {
		if (this.stopped) return;
		this.frameIndex += 1;
		const filename = `frame_${String(this.frameIndex).padStart(6, "0")}.png`;
		const filePath = join(this.framesDir, filename);
		writeFileSync(filePath, buffer);
		this.frames.push({ file: filename, timeMs: performance.now() });
	}

	async detach() {
		if (this.activeCdp) {
			if (this.activeHandler) {
				this.activeCdp.off("Page.screencastFrame", this.activeHandler);
			}
			try {
				await this.activeCdp.send("Page.stopScreencast");
			} catch {
				// Ignore errors if the target page already closed.
			}
			try {
				await this.activeCdp.detach();
			} catch {
				// Ignore detach errors on closed tabs.
			}
			this.activeCdp = null;
			this.activeHandler = null;
		}
	}

	async attach(page) {
		await this.detach();
		if (this.stopped) return;

		// Capture an immediate crisp baseline frame so tab switches never drop frames.
		try {
			const snap = await page.screenshot({ type: "png" });
			this._saveFrame(snap);
		} catch {
			// Ignore screenshot errors if page is navigating.
		}

		const cdp = await this.context.newCDPSession(page);
		const onFrame = async (evt) => {
			if (!this.stopped) {
				this._saveFrame(Buffer.from(evt.data, "base64"));
			}
			try {
				await cdp.send("Page.screencastFrameAck", { sessionId: evt.sessionId });
			} catch {
				// Ignore ack failures when closing or switching pages.
			}
		};
		cdp.on("Page.screencastFrame", onFrame);
		await cdp.send("Page.startScreencast", {
			format: "png",
			maxWidth: this.width,
			maxHeight: this.height,
			everyNthFrame: 1,
		});
		this.activeCdp = cdp;
		this.activeHandler = onFrame;
	}

	async finish(ffmpegExe, mp4Path) {
		const endTimeMs = performance.now();
		this.stopped = true;
		await this.detach();

		if (this.frames.length === 0) {
			throw new Error("No video frames were captured during walkthrough.");
		}

		const lines = [];
		for (let i = 0; i < this.frames.length; i += 1) {
			const current = this.frames[i];
			const nextTimeMs =
				i + 1 < this.frames.length ? this.frames[i + 1].timeMs : endTimeMs;
			const durationSec = Math.max(1 / 30, (nextTimeMs - current.timeMs) / 1000);
			lines.push(`file '${current.file}'`);
			lines.push(`duration ${durationSec.toFixed(4)}`);
		}
		// Repeat final frame without duration so FFmpeg concat honors the last pause.
		lines.push(`file '${this.frames[this.frames.length - 1].file}'`);

		const concatPath = join(this.framesDir, "frames.txt");
		writeFileSync(concatPath, `${lines.join("\n")}\n`, "utf8");

		const res = spawnSync(
			ffmpegExe,
			[
				"-y",
				"-f",
				"concat",
				"-safe",
				"0",
				"-i",
				concatPath,
				"-vf",
				"scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=accurate_rnd+full_chroma_int,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv",
				"-fps_mode",
				"cfr",
				"-r",
				"30",
				"-c:v",
				"libx264",
				"-preset",
				"medium",
				"-crf",
				"16",
				"-profile:v",
				"high",
				"-level",
				"4.1",
				"-colorspace",
				"bt709",
				"-color_primaries",
				"bt709",
				"-color_trc",
				"bt709",
				"-color_range",
				"tv",
				"-movflags",
				"+faststart",
				mp4Path,
			],
			{ stdio: "inherit" },
		);
		if (res.status !== 0 || !existsSync(mp4Path)) {
			throw new Error("FFmpeg failed to encode H.264 MP4 recording.");
		}
	}
}

async function moveCursorTo(page, locator) {
	await locator.scrollIntoViewIfNeeded();
	const box = await locator.boundingBox();
	if (box) {
		await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, {
			steps: 18,
		});
		await page.waitForTimeout(200);
	}
}

async function moveAndClick(page, locator, pauseAfterMs = 1500) {
	await moveCursorTo(page, locator);
	await locator.click();
	await page.waitForTimeout(pauseAfterMs);
}

async function smoothScroll(page, containerSelector, deltaY, steps = 14) {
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
				await new Promise((r) => setTimeout(r, 50));
			}
		},
		{ selector: containerSelector, totalY: deltaY, count: steps },
	);
}

async function installDemoCursor(page) {
	await page.addInitScript(() => {
		try {
			localStorage.setItem("color-scheme", "light");
		} catch {
			// Ignore storage access failure.
		}
		window.addEventListener("DOMContentLoaded", () => {
			if (document.getElementById("demo-cursor-ring")) return;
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
}

async function runWalkthrough(context, page, recorder, args) {
	await page.goto(args.url, { waitUntil: "networkidle" });
	await page.locator("h1.page-heading").waitFor({ state: "visible" });
	await page.evaluate(() => document.fonts.ready);
	await page.waitForTimeout(500);

	// Begin recording only once the UI is fully painted (prevents blank opening frames).
	await recorder.attach(page);
	await page.waitForTimeout(3000);

	// 1. Ranked company list overview, Signals tooltip, and CSV/JSON exports.
	const infoTooltipBtn = page.locator("button.info-icon-btn");
	if (await infoTooltipBtn.isVisible()) {
		await moveCursorTo(page, infoTooltipBtn);
		await page.waitForTimeout(2200);
	}

	const exportCsvBtn = page.getByRole("link", { name: /Export CSV/i });
	if (await exportCsvBtn.isVisible()) {
		const [download] = await Promise.all([
			page.waitForEvent("download").catch(() => null),
			moveAndClick(page, exportCsvBtn, 1600),
		]);
		if (download) await download.delete().catch(() => {});
	}
	await moveCursorTo(page, page.getByRole("link", { name: /Export JSON/i }));
	await page.waitForTimeout(1200);

	// 2. Drill into top ranked accounts: score calculation, outreach copy, evidence, and live source link.
	const rows = page.locator("table.accounts-table tbody tr");
	const rowCount = await rows.count();
	if (rowCount > 0) {
		await moveAndClick(page, page.locator("button.breakdown-toggle"), 2600);
		await moveAndClick(
			page,
			page.getByRole("button", { name: /Copy Angle/i }),
			2000,
		);
		await smoothScroll(page, null, 460, 16);
		await page.waitForTimeout(2600);
		await smoothScroll(page, null, 420, 14);
		await page.waitForTimeout(2200);

		// Open a verified external source link in a real tab, inspect it briefly, and return.
		const sourceLink = page.locator("a.source-link").first();
		if (await sourceLink.isVisible()) {
			const [popup] = await Promise.all([
				context.waitForEvent("page", { timeout: 10000 }).catch(() => null),
				moveAndClick(page, sourceLink, 500),
			]);
			if (popup) {
				await popup
					.waitForLoadState("domcontentloaded", { timeout: 10000 })
					.catch(() => {});
				await popup.waitForTimeout(900);
				await recorder.attach(popup);
				await popup.waitForTimeout(2800);
				await smoothScroll(popup, null, 280, 12);
				await popup.waitForTimeout(1800);
				await recorder.attach(page);
				await popup.close().catch(() => {});
				await page.waitForTimeout(1200);
			}
		}

		await smoothScroll(page, null, -880, 16);
		await page.waitForTimeout(1200);
	}

	if (rowCount > 1) {
		await moveAndClick(page, rows.nth(1), 2400);
		await moveAndClick(page, page.locator("button.breakdown-toggle"), 2200);
		await smoothScroll(page, null, 340, 12);
		await page.waitForTimeout(2200);
		await smoothScroll(page, null, -340, 12);
	}

	if (rowCount > 2) {
		await moveAndClick(page, rows.nth(2), 2200);
	}

	// 3. Demonstrate Tier, Source (SEC Filings), Signal, and Search filters.
	await moveAndClick(page, page.locator("#filter-tier"), 800);
	await moveAndClick(page, page.getByRole("option", { name: "Hot" }), 2200);
	await moveAndClick(page, page.locator("#filter-tier"), 700);
	await moveAndClick(page, page.getByRole("option", { name: "Warm" }), 2400);
	await moveAndClick(page, page.locator("#filter-tier"), 700);
	await moveAndClick(
		page,
		page.getByRole("option", { name: "All Tiers" }),
		1400,
	);

	await moveAndClick(page, page.locator("#filter-source"), 800);
	await moveAndClick(
		page,
		page.getByRole("option", { name: "SEC Filings" }),
		2600,
	);
	await smoothScroll(page, null, 260, 10);
	await page.waitForTimeout(1800);
	await smoothScroll(page, null, -260, 10);
	await moveAndClick(page, page.locator("#filter-source"), 700);
	await moveAndClick(
		page,
		page.getByRole("option", { name: "All Sources" }),
		1400,
	);

	await moveAndClick(page, page.locator("#filter-signal"), 800);
	await moveAndClick(
		page,
		page.getByRole("option", { name: /Material Shortages Disrupt Production/i }),
		2400,
	);
	await moveAndClick(page, page.locator("#filter-signal"), 700);
	await moveAndClick(
		page,
		page.getByRole("option", { name: "All Signals" }),
		1400,
	);

	const searchInput = page.locator("#filter-search");
	await moveAndClick(page, searchInput, 400);
	await searchInput.pressSequentially("kanban", { delay: 85 });
	await page.waitForTimeout(2400);
	const clearBtn = page.getByRole("button", { name: "Clear Search Filter" });
	if (await clearBtn.isVisible()) {
		await moveAndClick(page, clearBtn, 1600);
	}

	// 4. Run live Single-Company Lookup (Saronic) and live Broad ICP Scan.
	await moveAndClick(
		page,
		page.getByRole("button", { name: "Run Scan" }),
		1200,
	);
	await moveAndClick(
		page,
		page.getByRole("tab", { name: "Single-Company Lookup" }),
		900,
	);
	const lookupInput = page.locator("#lookup-target");
	await moveAndClick(page, lookupInput, 350);
	await lookupInput.pressSequentially("Saronic", { delay: 85 });
	await page.waitForTimeout(900);
	await moveAndClick(
		page,
		page.getByRole("button", { name: /Start Scan/i }),
		400,
	);
	await page
		.locator(".lookup-banner")
		.waitFor({ state: "visible", timeout: 45000 });
	await page.waitForTimeout(2800);
	await smoothScroll(page, null, 320, 12);
	await page.waitForTimeout(2000);
	await smoothScroll(page, null, -320, 12);

	const restoreBtn = page.getByRole("button", { name: "Restore Full List" });
	if (await restoreBtn.isVisible()) {
		await moveAndClick(page, restoreBtn, 1600);
	}

	// Open Broad ICP Scan: select 2 job boards + 2 non-job sources with keyword "shortage".
	await moveAndClick(
		page,
		page.getByRole("button", { name: "Run Scan" }),
		1100,
	);
	await moveAndClick(
		page,
		page.getByRole("tab", { name: "Broad ICP Scan" }),
		700,
	);
	const queryInput = page.locator("#scan-query");
	await moveAndClick(page, queryInput, 350);
	await queryInput.pressSequentially("shortage", { delay: 80 });
	await page.waitForTimeout(600);

	// Uncheck Greenhouse and Ashby so the live multi-source scan completes briskly in ~12s.
	for (const labelText of ["Greenhouse Boards", "Ashby Boards"]) {
		const cb = page.locator("label.custom-check", { hasText: labelText });
		if (await cb.isVisible()) {
			await moveAndClick(page, cb, 500);
		}
	}
	await page.waitForTimeout(900);
	await moveAndClick(
		page,
		page.getByRole("button", { name: /Start Scan/i }),
		500,
	);
	await page
		.locator(".dialog-panel")
		.waitFor({ state: "hidden", timeout: 60000 });
	await page.waitForTimeout(3000);

	const postScanRows = page.locator("table.accounts-table tbody tr");
	if ((await postScanRows.count()) > 1) {
		await moveAndClick(page, postScanRows.nth(1), 2200);
	}

	// 5. Run Logs view: telemetry, staffing filter counts, LLM tokens, and cost.
	await moveAndClick(
		page,
		page.getByRole("button", { name: "Run Logs" }),
		3200,
	);
	await smoothScroll(page, null, 280, 12);
	await page.waitForTimeout(2400);
	await smoothScroll(page, null, -280, 12);
	await page.waitForTimeout(1200);

	// 6. Evaluation view: precision/recall, live re-run, and failure-case analysis.
	await moveAndClick(
		page,
		page.getByRole("button", { name: "Evaluation" }),
		2600,
	);
	const rerunBtn = page.getByRole("button", { name: /Re-Run Evaluation/i });
	await moveAndClick(page, rerunBtn, 600);
	await page
		.getByRole("button", { name: /Re-Run Evaluation/i })
		.waitFor({ state: "visible", timeout: 60000 });
	await page.waitForTimeout(2600);
	await smoothScroll(page, null, 480, 16);
	await page.waitForTimeout(3200);
	await smoothScroll(page, null, 480, 16);
	await page.waitForTimeout(3000);
	await smoothScroll(page, null, -960, 16);
	await page.waitForTimeout(1500);

	// 7. Dark Theme showcase and closing Accounts workbench view.
	const themeBtn = page.getByRole("button", {
		name: /Switch to (Dark|Light) Theme/i,
	});
	await moveAndClick(page, themeBtn, 2200);
	await moveAndClick(
		page,
		page.getByRole("button", { name: "Accounts" }),
		1000,
	);
	await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
	await page.waitForTimeout(2600);
}

async function main() {
	const args = parseArgs(process.argv);
	ensurePlaywrightInstalled();
	const ffmpegExe = findH264Ffmpeg();
	console.log(`[record] Using H.264 FFmpeg binary: ${ffmpegExe}`);

	const { chromium } = require(PW_MODULE_PATH);
	const outDir = resolve(REPO_ROOT, args.out);
	const framesDir = resolve(REPO_ROOT, ".agent-local", "tmp", "video-frames");
	mkdirSync(outDir, { recursive: true });
	rmSync(framesDir, { recursive: true, force: true });
	mkdirSync(framesDir, { recursive: true });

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
	const finalMp4 = join(outDir, `${args.name}.mp4`);

	try {
		const context = await browser.newContext({
			viewport: { width: args.width, height: args.height },
			deviceScaleFactor: 1,
			colorScheme: "light",
			acceptDownloads: true,
		});
		const page = await context.newPage();
		page.on("console", (msg) => {
			if (msg.type() === "error") consoleErrors.push(msg.text());
		});
		page.on("pageerror", (err) => {
			consoleErrors.push(err.message);
		});

		await installDemoCursor(page);
		const recorder = new LosslessFrameRecorder(
			context,
			framesDir,
			args.width,
			args.height,
		);
		console.log("[record] Recording lossless PNG walkthrough frames.");
		await runWalkthrough(context, page, recorder, args);
		console.log(
			`[record] Captured ${recorder.frames.length} lossless compositor frames. Encoding H.264 MP4...`,
		);
		await recorder.finish(ffmpegExe, finalMp4);
		await context.close();
	} finally {
		await browser.close();
		if (devProc) killTree(devProc);
		rmSync(framesDir, { recursive: true, force: true });
	}

	console.log(`[record] Saved standard H.264 MP4 recording to ${finalMp4}`);
	spawnSync(ffmpegExe, ["-i", finalMp4], { stdio: "inherit" });

	if (consoleErrors.length > 0) {
		console.error("Console errors observed during recording:", consoleErrors);
		process.exitCode = 1;
	}
}

main().catch((err) => {
	console.error(err);
	process.exit(1);
});
