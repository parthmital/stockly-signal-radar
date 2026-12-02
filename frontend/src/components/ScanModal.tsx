import { useState, type FormEvent } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Loader2, Search, X } from "lucide-react";

const ALL_SOURCES = [
	{ id: "greenhouse", label: "Greenhouse boards" },
	{ id: "lever", label: "Lever boards" },
	{ id: "ashby", label: "Ashby boards" },
	{ id: "smartrecruiters", label: "SmartRecruiters" },
	{ id: "sec_edgar", label: "SEC EDGAR (10-K/10-Q)" },
	{ id: "google_news", label: "Google News RSS" },
];

interface ScanModalProps {
	open: boolean;
	isRunning: boolean;
	onOpenChange: (open: boolean) => void;
	onRunFullScan: (params: {
		query: string;
		region: string;
		sources: string[];
		use_cache: boolean;
	}) => Promise<void>;
	onLookupCompany: (params: {
		domain_or_name: string;
		use_cache: boolean;
	}) => Promise<void>;
}

export function ScanModal({
	open,
	isRunning,
	onOpenChange,
	onRunFullScan,
	onLookupCompany,
}: ScanModalProps) {
	const [mode, setMode] = useState<"scan" | "lookup">("scan");
	const [query, setQuery] = useState("");
	const [region, setRegion] = useState("US");
	const [companyTarget, setCompanyTarget] = useState("");
	const [selectedSources, setSelectedSources] = useState<string[]>(
		ALL_SOURCES.map((s) => s.id),
	);
	const [useCache, setUseCache] = useState(true);
	const [formError, setFormError] = useState("");

	function toggleSource(id: string) {
		setSelectedSources((prev) =>
			prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
		);
	}

	async function handleSubmit(event: FormEvent) {
		event.preventDefault();
		setFormError("");

		if (mode === "lookup") {
			if (!companyTarget.trim()) {
				setFormError("Enter a company domain or name to look up.");
				return;
			}
			await onLookupCompany({
				domain_or_name: companyTarget.trim(),
				use_cache: useCache,
			});
			return;
		}

		if (selectedSources.length === 0) {
			setFormError("Select at least one public source.");
			return;
		}
		await onRunFullScan({
			query: query.trim(),
			region: region.trim() || "US",
			sources: selectedSources,
			use_cache: useCache,
		});
	}

	return (
		<Dialog.Root open={open} onOpenChange={onOpenChange}>
			<Dialog.Portal>
				<Dialog.Overlay className="dialog-overlay">
					<Dialog.Content
						className="dialog-panel"
						aria-describedby="scan-dialog-desc"
					>
						<div className="dialog-header">
							<Dialog.Title className="dialog-title">
								Run Signal Radar scan
							</Dialog.Title>
							<Dialog.Close asChild>
								<button
									type="button"
									className="btn-ghost"
									aria-label="Close scan dialog"
								>
									<X size={18} aria-hidden="true" />
								</button>
							</Dialog.Close>
						</div>

						<p
							id="scan-dialog-desc"
							className="metric-sub"
							style={{ marginBottom: "12px" }}
						>
							Fetch public job postings, SEC filings, and news to detect
							verified Stockly buying signals.
						</p>

						<div
							className="nav-tabs"
							role="tablist"
							aria-label="Scan mode"
							style={{ marginBottom: "14px" }}
						>
							<button
								type="button"
								role="tab"
								aria-selected={mode === "scan"}
								className="nav-tab"
								style={{ flex: 1, justifyContent: "center" }}
								onClick={() => setMode("scan")}
							>
								Broad ICP scan
							</button>
							<button
								type="button"
								role="tab"
								aria-selected={mode === "lookup"}
								className="nav-tab"
								style={{ flex: 1, justifyContent: "center" }}
								onClick={() => setMode("lookup")}
							>
								Single-company lookup
							</button>
						</div>

						<form
							noValidate
							onSubmit={handleSubmit}
							style={{ display: "flex", flexDirection: "column", gap: "12px" }}
						>
							{mode === "scan" ? (
								<>
									<div className="field-group">
										<label className="field-label" htmlFor="scan-query">
											Optional keyword filter
										</label>
										<input
											id="scan-query"
											className="text-input"
											type="text"
											value={query}
											onChange={(e) => setQuery(e.target.value)}
											placeholder="Leave blank to scan all planning and manufacturing signals"
										/>
									</div>
									<div className="field-group">
										<label className="field-label" htmlFor="scan-region">
											Target region
										</label>
										<input
											id="scan-region"
											className="text-input"
											type="text"
											value={region}
											onChange={(e) => setRegion(e.target.value)}
											placeholder="US"
										/>
									</div>
									<div>
										<span className="field-label">Sources</span>
										<div className="checkbox-grid">
											{ALL_SOURCES.map((src) => (
												<label key={src.id} className="custom-check">
													<input
														type="checkbox"
														checked={selectedSources.includes(src.id)}
														onChange={() => toggleSource(src.id)}
													/>
													<span>{src.label}</span>
												</label>
											))}
										</div>
									</div>
								</>
							) : (
								<div className="field-group">
									<label className="field-label" htmlFor="lookup-target">
										Company domain or name
									</label>
									<input
										id="lookup-target"
										className="text-input"
										type="text"
										value={companyTarget}
										onChange={(e) => setCompanyTarget(e.target.value)}
										placeholder="rocketlabusa.com or Saronic"
									/>
								</div>
							)}

							<label className="custom-check">
								<input
									type="checkbox"
									checked={useCache}
									onChange={(e) => setUseCache(e.target.checked)}
								/>
								<span>Reuse cached raw documents for reproducible results</span>
							</label>

							{formError && (
								<div className="error-banner" role="alert">
									<span>{formError}</span>
								</div>
							)}

							<div
								style={{
									display: "flex",
									justifyContent: "flex-end",
									gap: "8px",
									marginTop: "4px",
								}}
							>
								<Dialog.Close asChild>
									<button type="button" className="btn-secondary">
										Cancel
									</button>
								</Dialog.Close>
								<button
									type="submit"
									className="btn-primary"
									disabled={isRunning}
								>
									{isRunning ? (
										<Loader2 size={15} className="spin" aria-hidden="true" />
									) : (
										<Search size={15} aria-hidden="true" />
									)}
									<span>{isRunning ? "Scanning sources…" : "Start scan"}</span>
								</button>
							</div>
						</form>
					</Dialog.Content>
				</Dialog.Overlay>
			</Dialog.Portal>
		</Dialog.Root>
	);
}
