/**
 * Cross-platform local launcher for Stockly Signal Radar.
 *
 * Purpose: Ensure .venv, frontend deps, and .env exist via stamped setup, then run FastAPI + Vite.
 * Inputs: Optional --no-open flag and environment variables from .env.
 * Outputs: Streams backend and frontend logs and cleans up child process trees on exit.
 * Run: npm run dev
 */

import { createHash } from "node:crypto";
import {
	existsSync,
	mkdirSync,
	readFileSync,
	writeFileSync,
	copyFileSync,
	rmSync,
} from "node:fs";
import { createServer } from "node:net";
import { join, resolve } from "node:path";
import { spawn, spawnSync } from "node:child_process";

const REPO_ROOT = resolve(import.meta.dirname, "..");
const IS_WIN = process.platform === "win32";
const VENV_DIR = join(REPO_ROOT, ".venv");
const VENV_PYTHON = IS_WIN
	? join(VENV_DIR, "Scripts", "python.exe")
	: join(VENV_DIR, "bin", "python");
const CACHE_DIR = join(REPO_ROOT, ".cache");
const STAMPS_PATH = join(CACHE_DIR, "setup-stamps.json");
const NO_OPEN = process.argv.includes("--no-open") || process.env.CI === "true";

function fileHash(relPath) {
	const full = join(REPO_ROOT, relPath);
	if (!existsSync(full)) return "";
	return createHash("sha256").update(readFileSync(full)).digest("hex");
}

function readStamps() {
	if (!existsSync(STAMPS_PATH)) return {};
	try {
		return JSON.parse(readFileSync(STAMPS_PATH, "utf8"));
	} catch {
		return {};
	}
}

function writeStamps(stamps) {
	mkdirSync(CACHE_DIR, { recursive: true });
	writeFileSync(STAMPS_PATH, JSON.stringify(stamps, null, 2));
}

function spawnNpm(args, cwd, extraEnv = process.env, stdio = "inherit") {
	if (IS_WIN) {
		return spawn("cmd.exe", ["/d", "/s", "/c", "npm.cmd", ...args], {
			cwd,
			env: extraEnv,
			stdio,
		});
	}
	return spawn("npm", args, { cwd, env: extraEnv, stdio });
}

function runAsync(command, args, opts = {}) {
	return new Promise((resolvePromise, rejectPromise) => {
		const child =
			command === "npm"
				? spawnNpm(
						args,
						opts.cwd ?? REPO_ROOT,
						opts.env ?? process.env,
						opts.stdio ?? "inherit",
					)
				: spawn(command, args, {
						cwd: opts.cwd ?? REPO_ROOT,
						env: opts.env ?? process.env,
						stdio: opts.stdio ?? "inherit",
					});
		let heartbeatTimer = null;
		if (opts.heartbeatLabel) {
			heartbeatTimer = setInterval(() => {
				console.log(`[setup] ${opts.heartbeatLabel} still running...`);
			}, 20000);
		}
		const onInterrupt = () => {
			if (heartbeatTimer) clearInterval(heartbeatTimer);
			console.log("\nSetup interrupted. Run npm run dev again to resume.");
			killTree(child);
			process.exit(130);
		};
		process.once("SIGINT", onInterrupt);
		if (IS_WIN) process.once("SIGBREAK", onInterrupt);
		child.on("exit", (code) => {
			if (heartbeatTimer) clearInterval(heartbeatTimer);
			process.removeListener("SIGINT", onInterrupt);
			if (IS_WIN) process.removeListener("SIGBREAK", onInterrupt);
			if (code === 0) resolvePromise();
			else
				rejectPromise(
					new Error(`${command} ${args.join(" ")} exited with code ${code}.`),
				);
		});
		child.on("error", (err) => {
			if (heartbeatTimer) clearInterval(heartbeatTimer);
			process.removeListener("SIGINT", onInterrupt);
			if (IS_WIN) process.removeListener("SIGBREAK", onInterrupt);
			rejectPromise(err);
		});
	});
}

function isPortBusy(port) {
	return new Promise((res) => {
		const srv = createServer();
		srv.once("error", () => res(true));
		srv.once("listening", () => {
			srv.close(() => res(false));
		});
		srv.listen(port, "127.0.0.1");
	});
}

async function ensureSetup() {
	mkdirSync(CACHE_DIR, { recursive: true });
	mkdirSync(join(CACHE_DIR, "pip"), { recursive: true });
	mkdirSync(join(CACHE_DIR, "npm"), { recursive: true });

	const envPath = join(REPO_ROOT, ".env");
	const exampleEnv = join(REPO_ROOT, ".env.example");
	if (!existsSync(envPath) && existsSync(exampleEnv)) {
		copyFileSync(exampleEnv, envPath);
		console.log("[setup] Created .env from .env.example.");
	}

	const stamps = readStamps();
	const pyHash = fileHash("pyproject.toml");
	const venvHealthy =
		existsSync(VENV_PYTHON) &&
		spawnSync(VENV_PYTHON, ["-m", "pip", "--version"], { stdio: "ignore" })
			.status === 0;

	if (!venvHealthy && existsSync(VENV_DIR)) {
		console.log("[setup] Rebuilding broken .venv.");
		rmSync(VENV_DIR, { recursive: true, force: true });
	}

	if (!existsSync(VENV_PYTHON)) {
		console.log("[setup] Creating Python .venv.");
		const sysPy = IS_WIN ? "python" : "python3";
		await runAsync(sysPy, ["-m", "venv", ".venv"]);
	}

	if (!venvHealthy || stamps.pythonHash !== pyHash) {
		console.log("[setup] Installing Python dependencies into .venv.");
		await runAsync(
			VENV_PYTHON,
			[
				"-m",
				"pip",
				"install",
				"-e",
				".[dev]",
				"--cache-dir",
				join(CACHE_DIR, "pip"),
				"--log",
				join(CACHE_DIR, "pip-install.log"),
			],
			{ heartbeatLabel: "Installing Python dependencies" },
		);
		stamps.pythonHash = pyHash;
		writeStamps(stamps);
	}

	const hasLockfile = existsSync(
		join(REPO_ROOT, "frontend", "package-lock.json"),
	);
	const nodeHash =
		fileHash("frontend/package-lock.json") || fileHash("frontend/package.json");
	const nodeHealthy = existsSync(join(REPO_ROOT, "frontend", "node_modules"));
	if (!nodeHealthy || stamps.nodeHash !== nodeHash) {
		console.log("[setup] Installing frontend dependencies.");
		await runAsync(
			"npm",
			[hasLockfile ? "ci" : "install", "--no-audit", "--no-fund"],
			{
				cwd: join(REPO_ROOT, "frontend"),
				env: { ...process.env, npm_config_cache: join(CACHE_DIR, "npm") },
				heartbeatLabel: "Installing frontend dependencies",
			},
		);
		stamps.nodeHash = nodeHash;
		writeStamps(stamps);
	}
}

async function waitForUrl(url, timeoutMs = 25000) {
	const deadline = Date.now() + timeoutMs;
	while (Date.now() < deadline) {
		try {
			const resp = await fetch(url);
			if (resp.ok) return true;
		} catch {
			// Server still booting
		}
		await new Promise((r) => setTimeout(r, 400));
	}
	return false;
}

function openBrowser(url) {
	if (process.platform === "win32") {
		spawn("cmd", ["/c", "start", "", url], {
			detached: true,
			stdio: "ignore",
		}).unref();
	} else if (process.platform === "darwin") {
		spawn("open", [url], { detached: true, stdio: "ignore" }).unref();
	} else {
		spawn("xdg-open", [url], { detached: true, stdio: "ignore" }).unref();
	}
}

function prefixStream(stream, label) {
	let buf = "";
	stream.on("data", (chunk) => {
		buf += chunk.toString();
		const lines = buf.split(/\r?\n/);
		buf = lines.pop() ?? "";
		for (const line of lines) {
			if (line.trim()) console.log(`[${label}] ${line}`);
		}
	});
}

function killTree(child) {
	if (!child || child.killed || child.pid === undefined) return;
	if (IS_WIN) {
		spawnSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], {
			stdio: "ignore",
		});
	} else {
		child.kill("SIGTERM");
	}
}

async function main() {
	await ensureSetup();

	if (await isPortBusy(8000)) {
		console.error(
			"[error] Port 8000 is already in use. Stop the conflicting process and retry.",
		);
		process.exit(1);
	}
	if (await isPortBusy(5173)) {
		console.error(
			"[error] Port 5173 is already in use. Stop the conflicting process and retry.",
		);
		process.exit(1);
	}

	console.log("[radar] Starting FastAPI backend on http://127.0.0.1:8000");
	const backend = spawn(
		VENV_PYTHON,
		["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
		{
			cwd: join(REPO_ROOT, "backend"),
			env: { ...process.env, PYTHONPATH: join(REPO_ROOT, "backend") },
			stdio: ["ignore", "pipe", "pipe"],
		},
	);
	prefixStream(backend.stdout, "api");
	prefixStream(backend.stderr, "api");

	console.log("[radar] Starting Vite frontend on http://localhost:5173");
	const frontend = spawnNpm(
		["run", "dev"],
		join(REPO_ROOT, "frontend"),
		process.env,
		["ignore", "pipe", "pipe"],
	);
	prefixStream(frontend.stdout, "web");
	prefixStream(frontend.stderr, "web");

	let shuttingDown = false;
	const shutdown = (code = 0) => {
		if (shuttingDown) return;
		shuttingDown = true;
		killTree(frontend);
		killTree(backend);
		process.exit(code);
	};

	process.on("SIGINT", () => shutdown(0));
	process.on("SIGTERM", () => shutdown(0));
	backend.on("exit", (code) => {
		if (!shuttingDown) {
			console.error(`[api] Exited unexpectedly with code ${code}.`);
			shutdown(code ?? 1);
		}
	});
	frontend.on("exit", (code) => {
		if (!shuttingDown) {
			console.error(`[web] Exited unexpectedly with code ${code}.`);
			shutdown(code ?? 1);
		}
	});

	const apiReady = await waitForUrl("http://127.0.0.1:8000/api/health");
	const webReady = await waitForUrl("http://127.0.0.1:5173");
	if (apiReady && webReady) {
		console.log(
			"[radar] Ready at http://localhost:5173 (API http://127.0.0.1:8000)",
		);
		if (!NO_OPEN) openBrowser("http://localhost:5173");
	}
}

main().catch((err) => {
	console.error("[error]", err.message);
	process.exit(1);
});
