import { useState } from "react";
import {
	ArrowUp,
	Check,
	ChevronDown,
	Copy,
	ExternalLink,
	Eye,
	Flame,
	Sparkles,
} from "lucide-react";
import { safeExternalUrl, toTitleCase } from "../api";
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
	job_posting: "Job Posting",
	sec_filing: "SEC Filing",
	news: "News Article",
};

export function CompanyInspector({ company }: CompanyInspectorProps) {
	const [copied, setCopied] = useState(false);
	const [showBreakdown, setShowBreakdown] = useState(false);

	if (!company) {
		return (
			<section
				id="account-inspector"
				className="panel-card inspector-panel"
				aria-label="Selected Account Evidence"
			>
				<div className="empty-state">
					<p>
						Select an Account From the Table to Inspect Verbatim Evidence and
						Outreach Angles.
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
			id="account-inspector"
			className="panel-card inspector-panel"
			aria-label={`Evidence for ${company.company}`}
		>
			<div key={company.company_id} className="inspector-body view-stage">
				<div className="inspector-header">
					<div>
						<div className="inspector-title-row">
							<h2 className="inspector-company">{company.company}</h2>
							<TierBadge tier={company.tier} />
						</div>
						<p className="inspector-meta">
							{company.domain || "Domain Pending"}, {company.location},{" "}
							{company.industry_label}, {company.employee_range} Employees
						</p>
						<a href="#ranked-accounts" className="mobile-jump-link">
							<ArrowUp size={14} aria-hidden="true" />
							<span>Back to Ranked Accounts</span>
						</a>
					</div>
					<div className="score-pill">
						<span className="score-number">{company.score.toFixed(2)}</span>
						<span className="field-label">Radar Score</span>
					</div>
				</div>

				<div className="handoff-box">
					<div className="handoff-top">
						<h3 className="section-heading">
							Outreach Angle for {company.likely_buyer_persona}
						</h3>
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
							<span>{copied ? "Copied Angle" : "Copy Angle"}</span>
						</button>
					</div>
					<p className="handoff-quote">{company.outreach_angle}</p>
				</div>

				<div>
					<h3 className="inspector-sublabel">Matched Stockly Modules</h3>
					<div className="module-row">
						{company.matched_stockly_modules.map((mod) => (
							<span key={mod} className="pill-tag">
								{mod}
							</span>
						))}
					</div>
				</div>

				<div className="breakdown-section">
					<button
						type="button"
						className="breakdown-toggle"
						aria-expanded={showBreakdown}
						onClick={() => setShowBreakdown((prev) => !prev)}
					>
						<span>Score Calculation</span>
						<ChevronDown
							size={16}
							className="breakdown-chevron"
							data-open={showBreakdown}
							aria-hidden="true"
						/>
					</button>
					<p className="metric-sub">
						{company.score_breakdown.tier_rule_note.replace(
							" >= ",
							" Meets Threshold ",
						)}
					</p>
					<div className="breakdown-collapse" data-open={showBreakdown}>
						<div className="breakdown-collapse-inner">
							<div className="breakdown-grid">
								<div>
									<span className="field-label">Signal Points</span>
									<div className="num-cell">
										{company.score_breakdown.signal_points_sum.toFixed(2)}
									</div>
								</div>
								<div>
									<span className="field-label">Source Multiplier</span>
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
						</div>
					</div>
				</div>

				<div>
					<h3 className="evidence-heading">
						Verified Evidence ({company.matches.length})
					</h3>
					<ul className="evidence-list">
						{company.matches.map((match) => {
							const safeUrl = safeExternalUrl(match.source_url);
							return (
								<li key={match.match_id} className="evidence-item">
									<div className="evidence-top">
										<h4 className="evidence-title">
											{toTitleCase(match.signal_name)}
										</h4>
										<div className="evidence-pills">
											<span className="pill-tag">
												{toTitleCase(match.strength)}
											</span>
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
									<p className="evidence-reason">{match.reason}</p>
									<div className="evidence-footer">
										<span>
											{SOURCE_LABELS[match.source_type] ?? match.source_type} (
											{toTitleCase(match.source_name.replace(/_/g, " "))}) ·{" "}
											{match.published_at || "Recent"}
										</span>
										{safeUrl ? (
											<a
												className="source-link"
												href={safeUrl}
												target="_blank"
												rel="noopener noreferrer"
											>
												<span>Open Source</span>
												<ExternalLink size={13} aria-hidden="true" />
											</a>
										) : (
											<span>Source URL Unavailable</span>
										)}
									</div>
								</li>
							);
						})}
					</ul>
				</div>
			</div>
		</section>
	);
}
