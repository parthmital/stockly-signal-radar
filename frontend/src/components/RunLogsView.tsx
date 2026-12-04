import { formatDetectorMode, toTitleCase } from "../api";
import type { RunLog } from "../types";

interface RunLogsViewProps {
	runs: RunLog[];
}

export function RunLogsView({ runs }: RunLogsViewProps) {
	const latest = runs[0];
	const totalTokens = latest
		? latest.llm_tokens_input + latest.llm_tokens_output
		: 0;

	return (
		<section
			className="view-stage"
			aria-label="Scan Observability and Run Logs"
		>
			{latest && (
				<div className="summary-strip">
					<div className="summary-cell">
						<p className="metric-label">Documents Fetched</p>
						<p className="metric-value">
							{latest.documents_fetched.toLocaleString()}
						</p>
						<p className="metric-sub">
							{latest.documents_cached_hits.toLocaleString()} Cached,{" "}
							{latest.documents_after_icp} ICP Matched
						</p>
					</div>
					<div className="summary-cell">
						<p className="metric-label">Staffing Filter</p>
						<p className="metric-value">{latest.staffing_dropped}</p>
						<p className="metric-sub">
							Dropped, {latest.staffing_resolved} Resolved to Client
						</p>
					</div>
					<div className="summary-cell">
						<p className="metric-label">Verified Quotes</p>
						<p className="metric-value">{latest.matches_found}</p>
						<p className="metric-sub">
							Across {latest.companies_ranked} Ranked Companies
						</p>
					</div>
					<div className="summary-cell">
						<p className="metric-label">Classifier Cost</p>
						<p className="metric-value">${latest.llm_cost_usd.toFixed(4)}</p>
						<p className="metric-sub">
							{formatDetectorMode(latest.llm_mode)} (
							{totalTokens.toLocaleString()} Tokens)
						</p>
					</div>
				</div>
			)}

			<div className="panel-card">
				<div className="panel-header">
					<h2 className="panel-title">Recent Scan Executions</h2>
				</div>
				{runs.length === 0 ? (
					<div className="empty-state">
						<p>
							No Scan Runs Recorded Yet. Select Run Scan to Fetch Public
							Sources.
						</p>
					</div>
				) : (
					<div
						className="table-wrapper"
						tabIndex={0}
						role="region"
						aria-label="Run History Table"
					>
						<table className="accounts-table">
							<caption>Historical Signal Radar Scan Runs and Telemetry</caption>
							<thead>
								<tr>
									<th scope="col">Run</th>
									<th scope="col">Mode</th>
									<th scope="col">Sources Hit</th>
									<th scope="col">Fetched / ICP</th>
									<th scope="col">Matches</th>
									<th scope="col">Errors</th>
									<th scope="col">LLM Cost</th>
								</tr>
							</thead>
							<tbody>
								{runs.map((run) => (
									<tr key={run.run_id}>
										<th scope="row">
											<span className="num-cell">{run.run_id}</span>
											<span className="company-sub">
												{run.started_at.slice(0, 19).replace("T", " ")} UTC
											</span>
										</th>
										<td data-label="Mode">
											{run.mode === "single_company"
												? "Single Company"
												: run.mode === "scheduled"
													? "Scheduled"
													: "On Demand"}
										</td>
										<td data-label="Sources">
											{run.sources_hit
												.map((s) => toTitleCase(s.replace(/_/g, " ")))
												.join(", ") || "None"}
										</td>
										<td data-label="Fetched" className="num-cell">
											{run.documents_fetched} / {run.documents_after_icp}
										</td>
										<td data-label="Matches" className="num-cell">
											{run.matches_found} ({run.companies_ranked} Companies)
										</td>
										<td data-label="Errors" className="num-cell">
											{run.errors.length}
										</td>
										<td data-label="Cost" className="num-cell">
											${run.llm_cost_usd.toFixed(4)}
										</td>
									</tr>
								))}
							</tbody>
						</table>
					</div>
				)}
			</div>
		</section>
	);
}
