import { useState } from "react";
import {
	Check,
	ChevronDown,
	ChevronUp,
	Copy,
	ExternalLink,
	Flame,
	Eye,
	Sparkles,
} from "lucide-react";
import type { ScoredCompany, Tier } from "../types";

interface CompanyInspectorProps {
	company: ScoredCompany | null;
}

export function TierBadge({ tier }: { tier: Tier }) {
	const className =
		tier === "Hot"
			? "tier-badge tier-hot"
			: tier === "Warm"
				? "tier-badge tier-warm"
				: "tier-badge tier-watch";
	const Icon = tier === "Hot" ? Flame : tier === "Warm" ? Sparkles : Eye;
	return (
		<span className={className}>
			<Icon size={12} aria-hidden="true" />
			<span>{tier}</span>
		</span>
	);
}

const SOURCE_LABELS: Record<string, string> = {
	job_posting: "Job posting",
	sec_filing: "SEC filing",
	news: "News article",
};

export function CompanyInspector({ company }: CompanyInspectorProps) {
	const [copied, setCopied] = useState(false);
	const [showBreakdown, setShowBreakdown] = useState(false);

	if (!company) {
		return (
			<section className="panel-card" aria-label="Account evidence">
				<div className="empty-state">
					<p>
						Select an account from the table to inspect verbatim evidence and
						outreach angles.
					</p>
				</div>
			</section>
		);
	}

	async function handleCopyOutreach() {
		if (!company) return;
		try {
			await navigator.clipboard.writeText(company.outreach_angle);
			setCopied(true);
			window.setTimeout(() => setCopied(false), 1800);
		} catch {
			setCopied(false);
		}
	}

	return (
		<section
			className="panel-card"
			aria-label={`Evidence for ${company.company}`}
		>
			<div className="panel-header">
				<h2 className="panel-title">Account drill-down</h2>
				<TierBadge tier={company.tier} />
			</div>

			<div className="inspector-body">
				<div className="inspector-header">
					<div>
						<h3 className="inspector-company">{company.company}</h3>
						<p className="inspector-meta">
							{company.domain || "Domain pending"} · {company.location} ·{" "}
							{company.industry_label} · {company.employee_range} employees
						</p>
					</div>
					<div className="score-pill">
						<span className="score-number">{company.score.toFixed(2)}</span>
						<span className="field-label">Radar score</span>
					</div>
				</div>

				<div className="handoff-box">
					<div className="handoff-top">
						<span className="section-heading">
							Sales hand-off · Likely buyer: {company.likely_buyer_persona}
						</span>
						<button
							type="button"
							className="btn-secondary"
							onClick={handleCopyOutreach}
						>
							{copied ? (
								<Check size={14} aria-hidden="true" />
							) : (
								<Copy size={14} aria-hidden="true" />
							)}
							<span>{copied ? "Copied angle" : "Copy angle"}</span>
						</button>
					</div>
					<p className="handoff-quote">{company.outreach_angle}</p>
				</div>

				<div>
					<h4 className="section-heading">Matched Stockly modules</h4>
					<div className="module-row" style={{ marginTop: "6px" }}>
						{company.matched_stockly_modules.map((mod) => (
							<span key={mod} className="pill-tag">
								{mod}
							</span>
						))}
					</div>
				</div>

				<div className="breakdown-panel">
					<button
						type="button"
						className="btn-ghost"
						style={{
							width: "100%",
							justifyContent: "space-between",
							padding: "4px 2px",
							minHeight: "32px",
						}}
						aria-expanded={showBreakdown}
						onClick={() => setShowBreakdown((prev) => !prev)}
					>
						<span className="section-heading">Score calculation</span>
						{showBreakdown ? (
							<ChevronUp size={15} aria-hidden="true" />
						) : (
							<ChevronDown size={15} aria-hidden="true" />
						)}
					</button>
					<p className="metric-sub">{company.score_breakdown.tier_rule_note}</p>
					{showBreakdown && (
						<div className="breakdown-grid">
							<div>
								<span className="field-label">Signal points</span>
								<div className="num-cell">
									{company.score_breakdown.signal_points_sum.toFixed(2)}
								</div>
							</div>
							<div>
								<span className="field-label">Source multiplier</span>
								<div className="num-cell">
									{company.score_breakdown.source_diversity_multiplier.toFixed(
										2,
									)}
									×
								</div>
							</div>
							<div>
								<span className="field-label">Corroboration</span>
								<div className="num-cell">
									+{company.score_breakdown.corroboration_bonus.toFixed(2)}
								</div>
							</div>
						</div>
					)}
				</div>

				<div>
					<h4 className="section-heading" style={{ marginBottom: "8px" }}>
						Verified evidence ({company.matches.length})
					</h4>
					<ul className="evidence-list">
						{company.matches.map((match) => (
							<li key={match.match_id} className="evidence-item">
								<div className="evidence-top">
									<h5 className="evidence-title">{match.signal_name}</h5>
									<div
										style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}
									>
										<span className="pill-tag">{match.strength}</span>
										<span
											className={
												match.match_type === "direct"
													? "pill-tag pill-direct"
													: "pill-tag"
											}
										>
											{match.match_type === "direct" ? "Direct" : "Indirect"}
										</span>
										<span className="pill-tag num-cell">
											{Math.round(match.confidence * 100)}%
										</span>
									</div>
								</div>
								<blockquote className="quote-block">
									“{match.evidence_quote}”
								</blockquote>
								<p className="metric-sub" style={{ marginBottom: "8px" }}>
									{match.reason}
								</p>
								<div className="evidence-footer">
									<span>
										{SOURCE_LABELS[match.source_type] ?? match.source_type} (
										{match.source_name}) · {match.published_at || "Recent"}
									</span>
									<a
										className="source-link"
										href={match.source_url}
										target="_blank"
										rel="noopener noreferrer"
									>
										<span>Open source</span>
										<ExternalLink size={12} aria-hidden="true" />
									</a>
								</div>
							</li>
						))}
					</ul>
				</div>
			</div>
		</section>
	);
}
