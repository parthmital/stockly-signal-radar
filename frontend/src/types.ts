export type SignalStrength =
	"Very high" | "High" | "Medium-high" | "Conditional" | "Low";
export type MatchType = "direct" | "indirect";
export type Tier = "Hot" | "Warm" | "Watch";
export type SourceType = "job_posting" | "sec_filing" | "news";

export interface SignalMatch {
	match_id: string;
	company: string;
	canonical_company: string;
	domain: string;
	signal_id: string;
	signal_name: string;
	strength: SignalStrength;
	match_type: MatchType;
	evidence_quote: string;
	source_type: SourceType;
	source_name: string;
	source_url: string;
	published_at: string;
	confidence: number;
	reason: string;
	stockly_alignment: string[];
	doc_id: string;
}

export interface ScoreContribution {
	signal_id: string;
	signal_name: string;
	strength: SignalStrength;
	match_type: MatchType;
	base_weight: number;
	confidence: number;
	recency_factor: number;
	repeat_multiplier: number;
	effective_points: number;
	source_types: string[];
}

export interface ScoreBreakdown {
	signal_points_sum: number;
	source_diversity_multiplier: number;
	corroboration_bonus: number;
	breadth_count: number;
	distinct_source_types: string[];
	has_high_or_very_high: boolean;
	tier_rule_note: string;
	contributions: ScoreContribution[];
}

export interface ScoredCompany {
	rank: number;
	company_id: string;
	company: string;
	domain: string;
	location: string;
	naics_code: string;
	industry_label: string;
	employee_range: string;
	score: number;
	tier: Tier;
	signal_count: number;
	distinct_signal_count: number;
	top_signals: string[];
	matched_stockly_modules: string[];
	date_last_seen: string;
	likely_buyer_persona: string;
	outreach_angle: string;
	score_breakdown: ScoreBreakdown;
	matches: SignalMatch[];
}

export interface RunError {
	source: string;
	target: string;
	message: string;
	retries: number;
}

export interface RunLog {
	run_id: string;
	mode: "on_demand" | "single_company" | "scheduled";
	status: "running" | "completed" | "failed";
	started_at: string;
	finished_at: string;
	query: string;
	region: string;
	sources_hit: string[];
	documents_fetched: number;
	documents_cached_hits: number;
	documents_after_icp: number;
	staffing_dropped: number;
	staffing_resolved: number;
	matches_found: number;
	companies_ranked: number;
	llm_mode: string;
	llm_tokens_input: number;
	llm_tokens_output: number;
	llm_cost_usd: number;
	cost_per_100_docs_usd: number;
	errors: RunError[];
}

export interface SignalDefinitionSummary {
	id: string;
	name: string;
	strength: SignalStrength;
	stockly_modules: string[];
	buyer_personas: string[];
}

export interface PrecisionRecallMetric {
	true_positives: number;
	false_positives: number;
	false_negatives: number;
	precision: number;
	recall: number;
	f1: number;
}

export interface EvaluationFailureCase {
	doc_id: string;
	company_name: string;
	title: string;
	expected_icp: boolean;
	predicted_icp: boolean;
	missed_signal_ids: string[];
	false_positive_signal_ids: string[];
	notes: string;
}

export interface EvaluationReport {
	total_documents: number;
	negative_controls: number;
	detector_mode: string;
	icp_filter_accuracy: number;
	direct_metrics: PrecisionRecallMetric;
	indirect_metrics: PrecisionRecallMetric;
	overall_metrics: PrecisionRecallMetric;
	failure_count: number;
	failure_cases: EvaluationFailureCase[];
}
