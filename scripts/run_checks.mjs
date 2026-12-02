/**
 * Runs repository-wide lint, type-check, unit/integration tests, and frontend production build.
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
const LINT_ONLY = process.argv.includes("--lint-only");

function runStep(label, command, args, cwd = REPO_ROOT) {
	console.log(`\n=== ${label} ===`);
	const res =
		IS_WIN && command === "npm"
			? spawnSync("cmd.exe", ["/d", "/s", "/c", "npm.cmd", ...args], {
					cwd,
					stdio: "inherit",
				})
			: spawnSync(command, args, { cwd, stdio: "inherit" });
	if (res.status !== 0) {
		process.exit(res.status ?? 1);
	}
}

runStep("Python lint (ruff)", VENV_PYTHON, [
	"-m",
	"ruff",
	"check",
	"backend",
	"scripts",
	"tests",
]);
runStep(
	"Frontend lint (eslint)",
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
