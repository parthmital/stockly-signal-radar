/**
 * Runs repository-wide lint, architecture boundary checks, clone detection, tests, and build.
 *
 * Purpose: Single command verification for CI and local pre-commit checks.
 * Inputs: Optional --lint-only flag.
 * Outputs: Exit code 0 if all checks pass, non-zero otherwise.
 * Run: npm test
 */

import { join, resolve } from "node:path";
import { spawnSync } from "node:child_process";

const REPO_ROOT = resolve(import.meta.dirname, "..");
const IS_WIN = process.platform === "win32";
const VENV_PYTHON = IS_WIN
	? join(REPO_ROOT, ".venv", "Scripts", "python.exe")
	: join(REPO_ROOT, ".venv", "bin", "python");
const VENV_LINT_IMPORTS = IS_WIN
	? join(REPO_ROOT, ".venv", "Scripts", "lint-imports.exe")
	: join(REPO_ROOT, ".venv", "bin", "lint-imports");
const JSCPD_SCRIPT = join(
	REPO_ROOT,
	"frontend",
	"node_modules",
	"jscpd",
	"run-jscpd.js",
);
const LINT_ONLY = process.argv.includes("--lint-only");

function runStep(label, command, args, cwd = REPO_ROOT, extraEnv = {}) {
	console.log(`\n=== ${label} ===`);
	const res =
		IS_WIN && command === "npm"
			? spawnSync("cmd.exe", ["/d", "/s", "/c", "npm.cmd", ...args], {
					cwd,
					env: { ...process.env, ...extraEnv },
					stdio: "inherit",
				})
			: spawnSync(command, args, {
					cwd,
					env: { ...process.env, ...extraEnv },
					stdio: "inherit",
				});
	if (res.status !== 0) {
		process.exit(res.status ?? 1);
	}
}

runStep("Python lint and security rules (ruff)", VENV_PYTHON, [
	"-m",
	"ruff",
	"check",
	"backend",
	"scripts",
	"tests",
]);
runStep(
	"Python architecture boundaries (import-linter)",
	VENV_LINT_IMPORTS,
	[],
	REPO_ROOT,
	{ PYTHONPATH: join(REPO_ROOT, "backend") },
);
runStep("Clone detection (jscpd)", process.execPath, [
	JSCPD_SCRIPT,
	"--min-tokens",
	"40",
	"--threshold",
	"3",
	"--reporters",
	"console",
	"backend/app",
	"frontend/src",
]);
runStep(
	"Frontend lint and boundaries (eslint)",
	"npm",
	["run", "lint"],
	join(REPO_ROOT, "frontend"),
);

if (!LINT_ONLY) {
	runStep("Backend tests (pytest)", VENV_PYTHON, ["-m", "pytest", "-v"]);
	runStep(
		"Frontend typecheck & build",
		"npm",
		["run", "build"],
		join(REPO_ROOT, "frontend"),
	);
}

console.log("\nAll repository checks passed.");
