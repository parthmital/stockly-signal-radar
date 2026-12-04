import { RefreshCw } from "lucide-react";
import { formatDetectorMode, formatSignalLabel } from "../api";
import type { EvaluationReport, SignalDefinitionSummary } from "../types";

interface EvaluationViewProps {
	report: EvaluationReport | null;
	signals: SignalDefinitionSummary[];
	isRefreshing: boolean;
	onRerun: () => Promise<void>;
}

function formatPct(value: number): string {
	return `${(value * 100).toFixed(1)}%`;
}

function formatDocLabel(docId: string): string {
	return docId.replace(/^eval_/, "Case ");
}

export function EvaluationView({
	report,
	signals,
	isRefreshing,
	onRerun,
}: EvaluationViewProps) {
	if (!report) {
		return (
			<section className="panel-card view-stage">
				<div className="empty-state">
					<p>Evaluation Benchmark Report Is Not Loaded Yet.</p>
					<button
						type="button"
						className="btn-primary"
						onClick={onRerun}
						disabled={isRefreshing}
					>
						Run Benchmark
					</button>
				</div>
			</section>
		);
	}

	const signalsById = new Map(signals.map((s) => [s.id, s.name]));

	return (
		<section
			className="view-stage"
			aria-label="Signal Detection Evaluation Metrics"
		>
			<div className="status-strip">
				<p className="status-meta">
					{report.total_documents} Labeled Documents ({report.negative_controls}{" "}
					Negative Controls), ICP Accuracy{" "}
					{formatPct(report.icp_filter_accuracy)},{" "}
					{formatDetectorMode(report.detector_mode)}
				</p>
				<button
					type="button"
					className="btn-secondary"
					onClick={onRerun}
					disabled={isRefreshing}
				>
					<RefreshCw size={14} aria-hidden="true" />
					<span>
						{isRefreshing ? "Running Benchmark…" : "Re-Run Evaluation"}
					</span>
				</button>
			</div>

			<div className="summary-strip">
				<div className="summary-cell">
					<p className="metric-label">Direct Precision / Recall</p>
					<p className="metric-value">
						{formatPct(report.direct_metrics.precision)} /{" "}
						{formatPct(report.direct_metrics.recall)}
					</p>
					<p className="metric-sub">
						TP {report.direct_metrics.true_positives}, FP{" "}
						{report.direct_metrics.false_positives}, FN{" "}
						{report.direct_metrics.false_negatives}
					</p>
				</div>
				<div className="summary-cell">
					<p className="metric-label">Indirect Precision / Recall</p>
					<p className="metric-value">
						{formatPct(report.indirect_metrics.precision)} /{" "}
						{formatPct(report.indirect_metrics.recall)}
					</p>
					<p className="metric-sub">
						TP {report.indirect_metrics.true_positives}, FP{" "}
						{report.indirect_metrics.false_positives}, FN{" "}
						{report.indirect_metrics.false_negatives}
					</p>
				</div>
				<div className="summary-cell">
					<p className="metric-label">Overall Precision / Recall</p>
					<p className="metric-value">
						{formatPct(report.overall_metrics.precision)} /{" "}
						{formatPct(report.overall_metrics.recall)}
					</p>
					<p className="metric-sub">
						Overall F1 {formatPct(report.overall_metrics.f1)}
					</p>
				</div>
				<div className="summary-cell">
					<p className="metric-label">Documented Failures</p>
					<p className="metric-value">{report.failure_count}</p>
					<p className="metric-sub">Edge Cases Requiring LLM Context</p>
				</div>
			</div>

			<div className="panel-card">
				<div className="panel-header">
					<h2 className="panel-title">Failure Cases and Root-Cause Analysis</h2>
				</div>
				<div className="failure-body">
					<ul className="evidence-list">
						{report.failure_cases.map((fc) => (
							<li key={fc.doc_id} className="evidence-item">
								<div className="evidence-top">
									<h3 className="evidence-title">
										{formatDocLabel(fc.doc_id)}: {fc.company_name} ({fc.title})
									</h3>
									<span className="pill-tag">
										Missed {fc.missed_signal_ids.length}, False Positive{" "}
										{fc.false_positive_signal_ids.length}
									</span>
								</div>
								{fc.missed_signal_ids.length > 0 && (
									<p className="evidence-reason">
										Missed Signals:{" "}
										{fc.missed_signal_ids
											.map((id) => formatSignalLabel(id, signalsById))
											.join(", ")}
									</p>
								)}
								{fc.false_positive_signal_ids.length > 0 && (
									<p className="evidence-reason">
										False Positives:{" "}
										{fc.false_positive_signal_ids
											.map((id) => formatSignalLabel(id, signalsById))
											.join(", ")}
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
