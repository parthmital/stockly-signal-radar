import type {
	EvaluationReport,
	RunLog,
	ScoredCompany,
	SignalDefinitionSummary,
} from "./types";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
	const resp = await fetch(url, init);
	if (!resp.ok) {
		const text = await resp.text();
		throw new Error(text || `Request failed with status ${resp.status}.`);
	}
	return (await resp.json()) as T;
}

export function fetchCompanies(params: {
	tier?: string;
	signal?: string;
	source?: string;
	search?: string;
}): Promise<ScoredCompany[]> {
	const query = new URLSearchParams();
	if (params.tier) query.set("tier", params.tier);
	if (params.signal) query.set("signal", params.signal);
	if (params.source) query.set("source", params.source);
	if (params.search) query.set("search", params.search);
	const qs = query.toString();
	return fetchJson<ScoredCompany[]>(`/api/companies${qs ? `?${qs}` : ""}`);
}

export function fetchRuns(): Promise<RunLog[]> {
	return fetchJson<RunLog[]>("/api/runs");
}

export function fetchSignalsConfig(): Promise<{
	signals: SignalDefinitionSummary[];
}> {
	return fetchJson<{ signals: SignalDefinitionSummary[] }>(
		"/api/config/signals",
	);
}

export function fetchEvaluationReport(): Promise<EvaluationReport> {
	return fetchJson<EvaluationReport>("/api/evaluation");
}

export function runEvaluationBenchmark(): Promise<EvaluationReport> {
	return fetchJson<EvaluationReport>("/api/evaluation/run", { method: "POST" });
}

export function startRadarScan(payload: {
	query: string;
	region: string;
	sources: string[];
	use_cache: boolean;
}): Promise<{ run: RunLog; companies: ScoredCompany[] }> {
	return fetchJson<{ run: RunLog; companies: ScoredCompany[] }>("/api/scans", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify(payload),
	});
}

export function lookupSingleCompany(payload: {
	domain_or_name: string;
	use_cache: boolean;
}): Promise<{ run: RunLog; companies: ScoredCompany[] }> {
	return fetchJson<{ run: RunLog; companies: ScoredCompany[] }>("/api/lookup", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify(payload),
	});
}

export function buildExportUrl(
	format: "csv" | "json",
	params: { tier?: string; signal?: string; source?: string; search?: string },
): string {
	const query = new URLSearchParams();
	if (params.tier) query.set("tier", params.tier);
	if (params.signal) query.set("signal", params.signal);
	if (params.source) query.set("source", params.source);
	if (params.search) query.set("search", params.search);
	const qs = query.toString();
	return `/api/export/${format}${qs ? `?${qs}` : ""}`;
}
