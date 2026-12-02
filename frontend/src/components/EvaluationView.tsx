import { RefreshCw } from "lucide-react";
import type { EvaluationReport } from "../types";

interface EvaluationViewProps {
	report: EvaluationReport | null;
	isRefreshing: boolean;
	onRerun: () => Promise<void>;
}

function formatPct(value: number): string {
	return `${(value * 100).toFixed(1)}%`;
}

export function EvaluationView({
	report,
	isRefreshing,
	onRerun,
}: EvaluationViewProps) {
	if (!report) {
		return (
			<section className="panel-card">
				<div className="empty-state">
					<p>Evaluation benchmark report is not loaded yet.</p>
					<button
						type="button"
						className="btn-primary"
						onClick={onRerun}
						disabled={isRefreshing}
					>
						Run benchmark
					</button>
				</div>
			</section>
		);
	}

	return (
		<section aria-label="Signal detection evaluation metrics">
			<div className="status-strip">
				<p className="status-meta">
					Benchmark set: {report.total_documents} labeled documents (
					{report.negative_controls} negative controls) · ICP filter accuracy{" "}
					{formatPct(report.icp_filter_accuracy)} · Mode: {report.detector_mode}
				</p>
				<button
					type="button"
					className="btn-secondary"
					onClick={onRerun}
					disabled={isRefreshing}
				>
					<RefreshCw size={14} aria-hidden="true" />
					<span>
						{isRefreshing ? "Running benchmark…" : "Re-run evaluation"}
					</span>
				</button>
			</div>

			<div className="metrics-strip">
				<div className="metric-box">
					<p className="metric-label">Direct precision / recall</p>
					<p className="metric-value">
						{formatPct(report.direct_metrics.precision)} /{" "}
						{formatPct(report.direct_metrics.recall)}
					</p>
					<p className="metric-sub">
						TP {report.direct_metrics.true_positives} · FP{" "}
						{report.direct_metrics.false_positives} · FN{" "}
						{report.direct_metrics.false_negatives}
					</p>
				</div>
				<div className="metric-box">
					<p className="metric-label">Indirect precision / recall</p>
					<p className="metric-value">
						{formatPct(report.indirect_metrics.precision)} /{" "}
						{formatPct(report.indirect_metrics.recall)}
					</p>
					<p className="metric-sub">
						TP {report.indirect_metrics.true_positives} · FP{" "}
						{report.indirect_metrics.false_positives} · FN{" "}
						{report.indirect_metrics.false_negatives}
					</p>
				</div>
				<div className="metric-box">
					<p className="metric-label">Overall precision / recall</p>
					<p className="metric-value">
						{formatPct(report.overall_metrics.precision)} /{" "}
						{formatPct(report.overall_metrics.recall)}
					</p>
					<p className="metric-sub">
						Overall F1: {formatPct(report.overall_metrics.f1)}
					</p>
				</div>
				<div className="metric-box">
					<p className="metric-label">Documented failures</p>
					<p className="metric-value">{report.failure_count}</p>
					<p className="metric-sub">Explicit edge cases analyzed below</p>
				</div>
			</div>

			<div className="panel-card">
				<div className="panel-header">
					<h2 className="panel-title">Failure cases and root-cause analysis</h2>
				</div>
				<div className="inspector-body">
					<ul className="evidence-list">
						{report.failure_cases.map((fc) => (
							<li key={fc.doc_id} className="evidence-item">
								<div className="evidence-top">
									<h3 className="evidence-title">
										{fc.doc_id} · {fc.company_name} ({fc.title})
									</h3>
									<span className="pill-tag">
										Missed: {fc.missed_signal_ids.length} · False positive:{" "}
										{fc.false_positive_signal_ids.length}
									</span>
								</div>
								{fc.missed_signal_ids.length > 0 && (
									<p className="metric-sub">
										Missed signals: {fc.missed_signal_ids.join(", ")}
									</p>
								)}
								{fc.false_positive_signal_ids.length > 0 && (
									<p className="metric-sub">
										False positives: {fc.false_positive_signal_ids.join(", ")}
									</p>
								)}
								<p className="handoff-quote">{fc.notes}</p>
							</li>
						))}
					</ul>
				</div>
			</div>
		</section>
	);
}
