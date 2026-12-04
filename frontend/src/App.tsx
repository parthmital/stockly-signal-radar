import { useEffect, useMemo, useState } from "react";
import * as Tooltip from "@radix-ui/react-tooltip";
import {
	Activity,
	AlertCircle,
	ArrowDown,
	BarChart3,
	Building2,
	Download,
	Info,
	Moon,
	Radar,
	ScanSearch,
	Sun,
	X,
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
	toTitleCase,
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

const VIEW_TITLES: Record<ActiveView, string> = {
	accounts: "Accounts | Stockly Signal Radar",
	logs: "Run Logs | Stockly Signal Radar",
	evaluation: "Evaluation | Stockly Signal Radar",
};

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

	const filterParams = useMemo(
		() => ({
			tier: tierFilter === "all" ? "" : tierFilter,
			signal: signalFilter === "all" ? "" : signalFilter,
			source: sourceFilter === "all" ? "" : sourceFilter,
			search: searchFilter.trim(),
		}),
		[tierFilter, signalFilter, sourceFilter, searchFilter],
	);

	useEffect(() => {
		document.title = VIEW_TITLES[activeView];
	}, [activeView]);

	useEffect(() => {
		const media = window.matchMedia("(prefers-color-scheme: dark)");
		const syncTheme = () => {
			setTheme(getCurrentResolvedTheme());
		};
		const handleStorage = (event: StorageEvent) => {
			if (event.key !== "color-scheme") return;
			const meta = document.querySelector('meta[name="color-scheme"]');
			if (event.newValue === "light" || event.newValue === "dark") {
				if (meta) meta.setAttribute("content", event.newValue);
			} else if (meta) {
				meta.setAttribute("content", "light dark");
			}
			syncTheme();
		};
		media.addEventListener("change", syncTheme);
		window.addEventListener("storage", handleStorage);
		return () => {
			media.removeEventListener("change", syncTheme);
			window.removeEventListener("storage", handleStorage);
		};
	}, []);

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
							: "Could Not Reach the Signal Radar Backend. Confirm FastAPI Is Running on Port 8000.",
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
				setSelectedCompanyId((prev) =>
					list.length > 0 && !list.some((c) => c.company_id === prev)
						? list[0].company_id
						: prev,
				);
			} catch {
				// Keep existing list if a filter request fails transiently.
			}
		}
		void refreshFiltered();
		return () => {
			cancelled = true;
		};
	}, [filterParams]);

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
				err instanceof Error ? err.message : "Scan Failed. Check Backend Logs.",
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
					`Showing Single-Company Lookup for “${payload.domain_or_name}”.`,
				);
			} else {
				setLookupBanner(
					`No Qualifying Signals Found for “${payload.domain_or_name}”.`,
				);
			}
			setScanModalOpen(false);
			setActiveView("accounts");
		} catch (err) {
			setErrorMessage(
				err instanceof Error
					? err.message
					: "Lookup Failed. Try a Different Domain or Name.",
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
				err instanceof Error ? err.message : "Could Not Run Evaluation.",
			);
		} finally {
			setIsEvalRunning(false);
		}
	}

	function selectCompanyRow(
		companyId: string,
		currentIndex: number,
		key?: string,
	) {
		if (key === "ArrowDown" && currentIndex < companies.length - 1) {
			setSelectedCompanyId(companies[currentIndex + 1].company_id);
			return;
		}
		if (key === "ArrowUp" && currentIndex > 0) {
			setSelectedCompanyId(companies[currentIndex - 1].company_id);
			return;
		}
		setSelectedCompanyId(companyId);
	}

	const selectedCompany =
		companies.find((c) => c.company_id === selectedCompanyId) ??
		companies[0] ??
		null;
	const latestRun = runs[0];

	return (
		<Tooltip.Provider delayDuration={250}>
			<div className="app-shell">
				<a href="#main-workbench" className="skip-link visually-hidden">
					Skip to Main Content
				</a>

				<header className="topbar">
					<div className="topbar-inner">
						<div className="brand-group">
							<div className="brand-mark" aria-hidden="true">
								<Radar size={18} />
							</div>
							<p className="brand-title">Stockly Signal Radar</p>
						</div>

						<nav className="nav-tabs" aria-label="Primary">
							<button
								type="button"
								className="nav-tab"
								aria-current={activeView === "accounts" ? "page" : undefined}
								data-state={activeView === "accounts" ? "active" : "inactive"}
								onClick={() => setActiveView("accounts")}
							>
								<Building2 size={15} aria-hidden="true" />
								<span>Accounts</span>
							</button>
							<button
								type="button"
								className="nav-tab"
								aria-current={activeView === "logs" ? "page" : undefined}
								data-state={activeView === "logs" ? "active" : "inactive"}
								onClick={() => setActiveView("logs")}
							>
								<Activity size={15} aria-hidden="true" />
								<span>Run Logs</span>
							</button>
							<button
								type="button"
								className="nav-tab"
								aria-current={activeView === "evaluation" ? "page" : undefined}
								data-state={activeView === "evaluation" ? "active" : "inactive"}
								onClick={() => setActiveView("evaluation")}
							>
								<BarChart3 size={15} aria-hidden="true" />
								<span>Evaluation</span>
							</button>
						</nav>

						<div className="topbar-actions">
							<button
								type="button"
								className="btn-ghost btn-icon"
								aria-label={
									theme === "dark"
										? "Switch to Light Theme"
										: "Switch to Dark Theme"
								}
								onClick={toggleColorScheme}
							>
								{theme === "dark" ? (
									<Sun size={18} aria-hidden="true" />
								) : (
									<Moon size={18} aria-hidden="true" />
								)}
							</button>
							<button
								type="button"
								className="btn-primary"
								onClick={() => setScanModalOpen(true)}
							>
								<ScanSearch size={16} aria-hidden="true" />
								<span>Run Scan</span>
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
						<div className="view-stage">
							<div className="status-strip">
								<div>
									<h1 className="page-heading">
										Accounts ({companies.length})
									</h1>
									<p className="status-meta">
										{latestRun
											? `Last Scan ${latestRun.started_at.slice(0, 10)}, ${latestRun.documents_after_icp} ICP Documents, ${latestRun.matches_found} Verified Quotes`
											: "Ready to Scan Public Manufacturing Sources"}
									</p>
								</div>
								<div className="action-row">
									<a
										className="btn-secondary"
										href={buildExportUrl("csv", filterParams)}
										download
									>
										<Download size={15} aria-hidden="true" />
										<span>Export CSV</span>
									</a>
									<a
										className="btn-secondary"
										href={buildExportUrl("json", filterParams)}
										download
									>
										<Download size={15} aria-hidden="true" />
										<span>Export JSON</span>
									</a>
								</div>
							</div>

							{lookupBanner && (
								<div className="lookup-banner">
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
										Restore Full List
									</button>
								</div>
							)}

							<div
								className="filter-bar"
								role="search"
								aria-label="Filter Ranked Accounts"
							>
								<div className="field-group grow">
									<label className="field-label" htmlFor="filter-search">
										Search Company, Domain, or Quote
									</label>
									<div className="search-wrap">
										<input
											id="filter-search"
											className={
												searchFilter
													? "text-input text-input-has-clear"
													: "text-input"
											}
											type="search"
											value={searchFilter}
											onChange={(e) => setSearchFilter(e.target.value)}
											placeholder="Company, Domain, or Quote"
										/>
										{searchFilter && (
											<button
												type="button"
												className="search-clear-btn"
												aria-label="Clear Search Filter"
												onClick={() => setSearchFilter("")}
											>
												<X size={15} aria-hidden="true" />
											</button>
										)}
									</div>
								</div>

								<CustomSelect
									id="filter-tier"
									label="Tier"
									value={tierFilter}
									onChange={setTierFilter}
									options={[
										{ value: "all", label: "All Tiers" },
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
										{ value: "all", label: "All Sources" },
										{ value: "job_posting", label: "Job Postings" },
										{ value: "sec_filing", label: "SEC Filings" },
										{ value: "news", label: "News Articles" },
									]}
								/>

								<CustomSelect
									id="filter-signal"
									label="Signal"
									value={signalFilter}
									onChange={setSignalFilter}
									options={[
										{ value: "all", label: "All Signals" },
										...signals.map((sig) => ({
											value: sig.id,
											label: toTitleCase(sig.name),
										})),
									]}
								/>
							</div>

							<div className="radar-grid">
								<section
									id="ranked-accounts"
									className="panel-card"
									aria-label="Ranked Companies"
								>
									<div className="panel-header">
										<h2 className="panel-title">Ranked Accounts</h2>
										{selectedCompany && (
											<a href="#account-inspector" className="mobile-jump-link">
												<span>View Detail</span>
												<ArrowDown size={14} aria-hidden="true" />
											</a>
										)}
									</div>

									{isLoading ? (
										<div className="empty-state">
											<p>Loading Ranked Accounts…</p>
										</div>
									) : companies.length === 0 ? (
										<div className="empty-state">
											<p>
												No Accounts Match the Current Filters. Adjust Filters or
												Start a New Scan.
											</p>
										</div>
									) : (
										<div
											className="table-wrapper"
											tabIndex={0}
											role="region"
											aria-label="Ranked Companies Table"
										>
											<table className="accounts-table">
												<caption>
													Ranked Manufacturing Accounts Matched to Stockly
													Buying Signals
												</caption>
												<thead>
													<tr>
														<th scope="col">Rank</th>
														<th scope="col">Company</th>
														<th scope="col">Tier</th>
														<th scope="col">Score</th>
														<th scope="col">
															<Tooltip.Root>
																<Tooltip.Trigger asChild>
																	<button
																		type="button"
																		className="tooltip-trigger"
																	>
																		<span>Signals</span>
																		<Info size={13} aria-hidden="true" />
																	</button>
																</Tooltip.Trigger>
																<Tooltip.Portal>
																	<Tooltip.Content
																		className="tooltip-content"
																		sideOffset={6}
																	>
																		Distinct Signal Types Matched Out of Total
																		Verified Quotes.
																	</Tooltip.Content>
																</Tooltip.Portal>
															</Tooltip.Root>
														</th>
														<th scope="col">Top Signal</th>
														<th scope="col">Last Seen</th>
													</tr>
												</thead>
												<tbody>
													{companies.map((co, idx) => {
														const isSelected =
															selectedCompany?.company_id === co.company_id;
														return (
															<tr
																key={co.company_id}
																data-selected={isSelected}
																tabIndex={0}
																aria-selected={isSelected}
																onClick={() =>
																	selectCompanyRow(co.company_id, idx)
																}
																onKeyDown={(e) => {
																	if (
																		e.key === "Enter" ||
																		e.key === " " ||
																		e.key === "ArrowDown" ||
																		e.key === "ArrowUp"
																	) {
																		e.preventDefault();
																		selectCompanyRow(co.company_id, idx, e.key);
																	}
																}}
															>
																<td data-label="Rank" className="num-cell">
																	#{co.rank}
																</td>
																<th scope="row">
																	{co.company}
																	<span className="company-sub">
																		{co.domain || "Domain Pending"},{" "}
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
																<td data-label="Top Signal">
																	{co.top_signals[0]
																		? toTitleCase(co.top_signals[0])
																		: "None"}
																</td>
																<td data-label="Last Seen" className="num-cell">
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
						</div>
					)}

					{activeView === "logs" && (
						<>
							<div className="status-strip">
								<h1 className="page-heading">Run Logs</h1>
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
								signals={signals}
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
		</Tooltip.Provider>
	);
}

export default App;
