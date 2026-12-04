import type {
	EvaluationReport,
	RunLog,
	ScoredCompany,
	SignalDefinitionSummary,
} from "./types";

export interface CompanyFilterQuery {
	tier?: string;
	signal?: string;
	source?: string;
	search?: string;
}

function buildFilterQueryString(params: CompanyFilterQuery): string {
	const query = new URLSearchParams();
	if (params.tier) query.set("tier", params.tier);
	if (params.signal) query.set("signal", params.signal);
	if (params.source) query.set("source", params.source);
	if (params.search) query.set("search", params.search);
	const qs = query.toString();
	return qs ? `?${qs}` : "";
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
	const resp = await fetch(url, init);
	if (!resp.ok) {
		const raw = await resp.text();
		let message = `Request Failed With Status ${resp.status}.`;
		if (raw) {
			try {
				const parsed = JSON.parse(raw) as { detail?: unknown };
				if (typeof parsed.detail === "string" && parsed.detail.trim()) {
					message = parsed.detail;
				}
			} catch {
				message = raw;
			}
		}
		throw new Error(message);
	}
	return (await resp.json()) as T;
}

export function fetchCompanies(
	params: CompanyFilterQuery,
): Promise<ScoredCompany[]> {
	return fetchJson<ScoredCompany[]>(
		`/api/companies${buildFilterQueryString(params)}`,
	);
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
	params: CompanyFilterQuery,
): string {
	return `/api/export/${format}${buildFilterQueryString(params)}`;
}

/** Allow only http(s) URLs before binding external links to anchor hrefs. */
export function safeExternalUrl(rawUrl: string): string | null {
	const trimmed = rawUrl.trim();
	if (!trimmed) return null;
	try {
		const parsed = new URL(trimmed);
		if (parsed.protocol === "https:" || parsed.protocol === "http:") {
			return parsed.toString();
		}
		return null;
	} catch {
		return null;
	}
}

const MODE_LABELS: Record<string, string> = {
	semantic_frame_fallback: "Local Semantic Frames",
	"llm:openai": "OpenAI Classifier",
	"llm:gemini": "Gemini Classifier",
	"llm:anthropic": "Anthropic Classifier",
	"llm:deepseek": "DeepSeek Classifier",
	"llm:ollama": "Ollama Local Model",
};

export function formatDetectorMode(mode: string): string {
	return MODE_LABELS[mode] ?? "Local Semantic Frames";
}

export function formatSignalLabel(
	signalId: string,
	signalsById: Map<string, string>,
): string {
	const found = signalsById.get(signalId);
	if (found) return toTitleCase(found);
	return toTitleCase(signalId.replace(/_/g, " "));
}

const MINOR_TITLE_WORDS = new Set([
	"a",
	"an",
	"and",
	"as",
	"at",
	"by",
	"for",
	"from",
	"in",
	"of",
	"on",
	"or",
	"the",
	"to",
	"via",
	"with",
]);

export function toTitleCase(text: string): string {
	const words = text.trim().split(/\s+/);
	return words
		.map((word, index) => {
			if (!word) return word;
			if (/^[A-Z0-9/&.-]+$/.test(word) && word.length > 1) return word;
			const lower = word.toLowerCase();
			if (
				index > 0 &&
				index < words.length - 1 &&
				MINOR_TITLE_WORDS.has(lower)
			) {
				return lower;
			}
			return lower.charAt(0).toUpperCase() + lower.slice(1);
		})
		.join(" ");
}
