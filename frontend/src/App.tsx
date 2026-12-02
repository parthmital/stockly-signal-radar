import { useEffect, useState } from "react";
import {
	Activity,
	AlertCircle,
	BarChart3,
	Building2,
	Download,
	Moon,
	Radar,
	ScanSearch,
	Sun,
} from "lucide-react";
import {
	buildExportUrl,
	fetchCompanies,
	fetchEvaluationReport,
	fetchRuns,
	fetchSignalsConfig,
	lookupSingleCompany,
	runEvaluationBenchmark,
	startRadarScan,
} from "./api";
import { CompanyInspector, TierBadge } from "./components/CompanyInspector";
import { CustomSelect } from "./components/CustomSelect";
import { EvaluationView } from "./components/EvaluationView";
import { RunLogsView } from "./components/RunLogsView";
import { ScanModal } from "./components/ScanModal";
import type {
	EvaluationReport,
	RunLog,
	ScoredCompany,
	SignalDefinitionSummary,
} from "./types";

type ActiveView = "accounts" | "logs" | "evaluation";

function getCurrentResolvedTheme(): "light" | "dark" {
	const meta = document
		.querySelector('meta[name="color-scheme"]')
		?.getAttribute("content");
	if (meta === "light" || meta === "dark") return meta;
	return window.matchMedia("(prefers-color-scheme: dark)").matches
		? "dark"
		: "light";
}

export function App() {
	const [activeView, setActiveView] = useState<ActiveView>("accounts");
	const [companies, setCompanies] = useState<ScoredCompany[]>([]);
	const [selectedCompanyId, setSelectedCompanyId] = useState<string>("");
	const [runs, setRuns] = useState<RunLog[]>([]);
	const [signals, setSignals] = useState<SignalDefinitionSummary[]>([]);
	const [evalReport, setEvalReport] = useState<EvaluationReport | null>(null);

	const [tierFilter, setTierFilter] = useState("all");
	const [signalFilter, setSignalFilter] = useState("all");
	const [sourceFilter, setSourceFilter] = useState("all");
	const [searchFilter, setSearchFilter] = useState("");

	const [isLoading, setIsLoading] = useState(true);
	const [isScanning, setIsScanning] = useState(false);
	const [isEvalRunning, setIsEvalRunning] = useState(false);
	const [scanModalOpen, setScanModalOpen] = useState(false);
	const [errorMessage, setErrorMessage] = useState("");
	const [lookupBanner, setLookupBanner] = useState("");
	const [theme, setTheme] = useState<"light" | "dark">(() =>
		getCurrentResolvedTheme(),
	);

	const filterParams = {
		tier: tierFilter === "all" ? "" : tierFilter,
		signal: signalFilter === "all" ? "" : signalFilter,
		source: sourceFilter === "all" ? "" : sourceFilter,
		search: searchFilter.trim(),
	};

	useEffect(() => {
		let cancelled = false;
		async function loadInitial() {
			setIsLoading(true);
			setErrorMessage("");
			try {
				const [coList, runList, sigResp, evalData] = await Promise.all([
					fetchCompanies({}),
					fetchRuns(),
					fetchSignalsConfig(),
					fetchEvaluationReport().catch(() => null),
				]);
				if (cancelled) return;
				setCompanies(coList);
				if (coList.length > 0) setSelectedCompanyId(coList[0].company_id);
				setRuns(runList);
				setSignals(sigResp.signals);
				setEvalReport(evalData);
			} catch (err) {
				if (!cancelled) {
					setErrorMessage(
						err instanceof Error
							? err.message
							: "Could not reach the Signal Radar backend. Confirm FastAPI is running on port 8000.",
					);
				}
			} finally {
				if (!cancelled) setIsLoading(false);
			}
		}
		void loadInitial();
		return () => {
			cancelled = true;
		};
	}, []);

	useEffect(() => {
		let cancelled = false;
		async function refreshFiltered() {
			try {
				const list = await fetchCompanies(filterParams);
				if (cancelled) return;
				setCompanies(list);
				if (
					list.length > 0 &&
					!list.some((c) => c.company_id === selectedCompanyId)
				) {
					setSelectedCompanyId(list[0].company_id);
				}
			} catch {
				// Keep existing view if filter request fails transiently
			}
		}
		void refreshFiltered();
		return () => {
			cancelled = true;
		};
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [tierFilter, signalFilter, sourceFilter, searchFilter]);

	function toggleColorScheme() {
		const systemPref = window.matchMedia("(prefers-color-scheme: dark)").matches
			? "dark"
			: "light";
		const nextTheme = theme === "dark" ? "light" : "dark";
		const meta = document.querySelector('meta[name="color-scheme"]');
		try {
			if (nextTheme === systemPref) {
				localStorage.removeItem("color-scheme");
				if (meta) meta.setAttribute("content", "light dark");
			} else {
				localStorage.setItem("color-scheme", nextTheme);
				if (meta) meta.setAttribute("content", nextTheme);
			}
		} catch {
			if (meta) meta.setAttribute("content", nextTheme);
		}
		setTheme(nextTheme);
	}

	async function handleRunFullScan(payload: {
		query: string;
		region: string;
		sources: string[];
		use_cache: boolean;
	}) {
		setIsScanning(true);
		setErrorMessage("");
		setLookupBanner("");
		try {
			const res = await startRadarScan(payload);
			setCompanies(res.companies);
			if (res.companies.length > 0)
				setSelectedCompanyId(res.companies[0].company_id);
			setRuns((prev) => [res.run, ...prev]);
			setScanModalOpen(false);
			setActiveView("accounts");
		} catch (err) {
			setErrorMessage(
				err instanceof Error ? err.message : "Scan failed. Check backend logs.",
			);
		} finally {
			setIsScanning(false);
		}
	}

	async function handleLookupCompany(payload: {
		domain_or_name: string;
		use_cache: boolean;
	}) {
		setIsScanning(true);
		setErrorMessage("");
		try {
			const res = await lookupSingleCompany(payload);
			setRuns((prev) => [res.run, ...prev]);
			if (res.companies.length > 0) {
				setCompanies(res.companies);
				setSelectedCompanyId(res.companies[0].company_id);
				setLookupBanner(
					`Showing single-company lookup for "${payload.domain_or_name}".`,
				);
			} else {
				setLookupBanner(
					`No qualifying signals found for "${payload.domain_or_name}".`,
				);
			}
			setScanModalOpen(false);
			setActiveView("accounts");
		} catch (err) {
			setErrorMessage(
				err instanceof Error
					? err.message
					: "Lookup failed. Try a different domain or name.",
			);
		} finally {
			setIsScanning(false);
		}
	}

	async function handleRerunEvaluation() {
		setIsEvalRunning(true);
		setErrorMessage("");
		try {
			const report = await runEvaluationBenchmark();
			setEvalReport(report);
		} catch (err) {
			setErrorMessage(
				err instanceof Error ? err.message : "Could not run evaluation.",
			);
		} finally {
			setIsEvalRunning(false);
		}
	}

	const selectedCompany =
		companies.find((c) => c.company_id === selectedCompanyId) ??
		companies[0] ??
		null;
	const latestRun = runs[0];

	return (
		<div className="app-shell">
			<a href="#main-workbench" className="skip-link visually-hidden">
				Skip to main content
			</a>

			<header className="topbar">
				<div className="topbar-inner">
					<div className="brand-group">
						<div className="brand-mark" aria-hidden="true">
							<Radar size={18} />
						</div>
						<div>
							<p className="brand-title">Stockly Signal Radar</p>
							<p className="brand-subtitle">
								Analytos Labs · Manufacturing buying intelligence
							</p>
						</div>
					</div>

					<nav className="nav-tabs" aria-label="Primary">
						<button
							type="button"
							className="nav-tab"
							aria-current={activeView === "accounts" ? "page" : undefined}
							data-state={activeView === "accounts" ? "active" : "inactive"}
							onClick={() => setActiveView("accounts")}
						>
							<Building2 size={14} aria-hidden="true" />
							<span>Accounts</span>
						</button>
						<button
							type="button"
							className="nav-tab"
							aria-current={activeView === "logs" ? "page" : undefined}
							data-state={activeView === "logs" ? "active" : "inactive"}
							onClick={() => setActiveView("logs")}
						>
							<Activity size={14} aria-hidden="true" />
							<span>Run logs</span>
						</button>
						<button
							type="button"
							className="nav-tab"
							aria-current={activeView === "evaluation" ? "page" : undefined}
							data-state={activeView === "evaluation" ? "active" : "inactive"}
							onClick={() => setActiveView("evaluation")}
						>
							<BarChart3 size={14} aria-hidden="true" />
							<span>Evaluation</span>
						</button>
					</nav>

					<div className="topbar-actions">
						<button
							type="button"
							className="btn-ghost"
							aria-label={
								theme === "dark"
									? "Switch to light theme"
									: "Switch to dark theme"
							}
							onClick={toggleColorScheme}
						>
							{theme === "dark" ? (
								<Sun size={16} aria-hidden="true" />
							) : (
								<Moon size={16} aria-hidden="true" />
							)}
						</button>
						<button
							type="button"
							className="btn-primary"
							onClick={() => setScanModalOpen(true)}
						>
							<ScanSearch size={15} aria-hidden="true" />
							<span>Run scan</span>
						</button>
					</div>
				</div>
			</header>

			<main id="main-workbench" className="main-content" tabIndex={-1}>
				{errorMessage && (
					<div className="error-banner" role="alert">
						<AlertCircle size={16} aria-hidden="true" />
						<span>{errorMessage}</span>
					</div>
				)}

				{activeView === "accounts" && (
					<>
						<div className="status-strip">
							<div>
								<h1 className="page-heading">Accounts ({companies.length})</h1>
								<p className="status-meta">
									{latestRun
										? `Last scan ${latestRun.started_at.slice(0, 10)} · ${latestRun.documents_after_icp} ICP documents · ${latestRun.matches_found} verified quotes`
										: "Ready to scan public manufacturing sources"}
								</p>
							</div>
							<div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
								<a
									className="btn-secondary"
									href={buildExportUrl("csv", filterParams)}
									download
								>
									<Download size={14} aria-hidden="true" />
									<span>Export CSV</span>
								</a>
								<a
									className="btn-secondary"
									href={buildExportUrl("json", filterParams)}
									download
								>
									<Download size={14} aria-hidden="true" />
									<span>Export JSON</span>
								</a>
							</div>
						</div>

						{lookupBanner && (
							<div
								className="handoff-box"
								style={{
									marginBottom: "12px",
									display: "flex",
									justifyContent: "space-between",
									alignItems: "center",
								}}
							>
								<span className="status-meta">{lookupBanner}</span>
								<button
									type="button"
									className="btn-ghost"
									onClick={async () => {
										setLookupBanner("");
										const full = await fetchCompanies(filterParams);
										setCompanies(full);
										if (full.length > 0)
											setSelectedCompanyId(full[0].company_id);
									}}
								>
									Restore full list
								</button>
							</div>
						)}

						<div
							className="filter-bar"
							role="search"
							aria-label="Filter ranked accounts"
						>
							<div className="field-group grow">
								<label className="field-label" htmlFor="filter-search">
									Search company, domain, or quote
								</label>
								<input
									id="filter-search"
									className="text-input"
									type="search"
									value={searchFilter}
									onChange={(e) => setSearchFilter(e.target.value)}
									placeholder="Filter by company, domain, or quote text"
								/>
							</div>

							<CustomSelect
								id="filter-tier"
								label="Tier"
								value={tierFilter}
								onChange={setTierFilter}
								options={[
									{ value: "all", label: "All tiers" },
									{ value: "Hot", label: "Hot" },
									{ value: "Warm", label: "Warm" },
									{ value: "Watch", label: "Watch" },
								]}
							/>

							<CustomSelect
								id="filter-source"
								label="Source"
								value={sourceFilter}
								onChange={setSourceFilter}
								options={[
									{ value: "all", label: "All sources" },
									{ value: "job_posting", label: "Job postings" },
									{ value: "sec_filing", label: "SEC filings" },
									{ value: "news", label: "News articles" },
								]}
							/>

							<CustomSelect
								id="filter-signal"
								label="Signal"
								value={signalFilter}
								onChange={setSignalFilter}
								options={[
									{ value: "all", label: "All signals" },
									...signals.map((sig) => ({ value: sig.id, label: sig.name })),
								]}
							/>
						</div>

						<div className="radar-grid">
							<section className="panel-card" aria-label="Ranked companies">
								<div className="panel-header">
									<h2 className="panel-title">
										Ranked US manufacturing accounts
									</h2>
								</div>

								{isLoading ? (
									<div className="empty-state">
										<p>Loading ranked accounts…</p>
									</div>
								) : companies.length === 0 ? (
									<div className="empty-state">
										<p>
											No accounts match the current filters. Adjust filters or
											start a new scan.
										</p>
									</div>
								) : (
									<div
										className="table-wrapper"
										tabIndex={0}
										role="region"
										aria-label="Ranked companies table"
									>
										<table className="accounts-table">
											<caption>
												Ranked manufacturing accounts matched to Stockly buying
												signals
											</caption>
											<thead>
												<tr>
													<th scope="col">Rank</th>
													<th scope="col">Company</th>
													<th scope="col">Tier</th>
													<th scope="col">Score</th>
													<th scope="col">Signals</th>
													<th scope="col">Top signal</th>
													<th scope="col">Last seen</th>
												</tr>
											</thead>
											<tbody>
												{companies.map((co) => {
													const isSelected =
														selectedCompany?.company_id === co.company_id;
													return (
														<tr
															key={co.company_id}
															data-selected={isSelected}
															tabIndex={0}
															aria-selected={isSelected}
															onClick={() =>
																setSelectedCompanyId(co.company_id)
															}
															onKeyDown={(e) => {
																if (e.key === "Enter" || e.key === " ") {
																	e.preventDefault();
																	setSelectedCompanyId(co.company_id);
																}
															}}
														>
															<td data-label="Rank" className="num-cell">
																#{co.rank}
															</td>
															<th scope="row">
																{co.company}
																<span className="company-sub">
																	{co.domain || "Domain pending"} ·{" "}
																	{co.location}
																</span>
															</th>
															<td data-label="Tier">
																<TierBadge tier={co.tier} />
															</td>
															<td data-label="Score" className="num-cell">
																{co.score.toFixed(2)}
															</td>
															<td data-label="Signals" className="num-cell">
																{co.distinct_signal_count} / {co.signal_count}
															</td>
															<td data-label="Top signal">
																{co.top_signals[0] || "None"}
															</td>
															<td data-label="Last seen" className="num-cell">
																{co.date_last_seen}
															</td>
														</tr>
													);
												})}
											</tbody>
										</table>
									</div>
								)}
							</section>

							<CompanyInspector company={selectedCompany} />
						</div>
					</>
				)}

				{activeView === "logs" && (
					<>
						<div className="status-strip">
							<h1 className="page-heading">Run logs</h1>
						</div>
						<RunLogsView runs={runs} />
					</>
				)}

				{activeView === "evaluation" && (
					<>
						<div className="status-strip">
							<h1 className="page-heading">Evaluation</h1>
						</div>
						<EvaluationView
							report={evalReport}
							isRefreshing={isEvalRunning}
							onRerun={handleRerunEvaluation}
						/>
					</>
				)}
			</main>

			<ScanModal
				open={scanModalOpen}
				isRunning={isScanning}
				onOpenChange={setScanModalOpen}
				onRunFullScan={handleRunFullScan}
				onLookupCompany={handleLookupCompany}
			/>
		</div>
	);
}

export default App;
