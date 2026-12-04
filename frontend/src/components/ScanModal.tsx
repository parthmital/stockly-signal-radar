import { useState, type FormEvent } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import * as Tabs from "@radix-ui/react-tabs";
import { Check, Loader2, Search, X } from "lucide-react";

const ALL_SOURCES = [
	{ id: "greenhouse", label: "Greenhouse Boards" },
	{ id: "lever", label: "Lever Boards" },
	{ id: "ashby", label: "Ashby Boards" },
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
				setFormError("Enter a Company Domain or Name to Look Up.");
				return;
			}
			await onLookupCompany({
				domain_or_name: companyTarget.trim(),
				use_cache: useCache,
			});
			return;
		}

		if (selectedSources.length === 0) {
			setFormError("Select at Least One Public Source.");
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
								Run Signal Radar Scan
							</Dialog.Title>
							<Dialog.Close asChild>
								<button
									type="button"
									className="btn-ghost btn-icon"
									aria-label="Close Scan Dialog"
								>
									<X size={18} aria-hidden="true" />
								</button>
							</Dialog.Close>
						</div>

						<p id="scan-dialog-desc" className="dialog-desc">
							Fetch Public Job Postings, SEC Filings, and News to Detect
							Verified Stockly Buying Signals.
						</p>

						<Tabs.Root
							value={mode}
							onValueChange={(val) => {
								setFormError("");
								setMode(val as "scan" | "lookup");
							}}
						>
							<Tabs.List
								className="nav-tabs dialog-tabs"
								aria-label="Scan Mode"
							>
								<Tabs.Trigger value="scan" className="nav-tab">
									Broad ICP Scan
								</Tabs.Trigger>
								<Tabs.Trigger value="lookup" className="nav-tab">
									Single-Company Lookup
								</Tabs.Trigger>
							</Tabs.List>

							<form noValidate onSubmit={handleSubmit} className="dialog-form">
								<Tabs.Content value="scan" className="dialog-form view-stage">
									<div className="field-group">
										<label className="field-label" htmlFor="scan-query">
											Keyword Filter (Optional)
										</label>
										<input
											id="scan-query"
											className="text-input"
											type="text"
											value={query}
											onChange={(e) => setQuery(e.target.value)}
											placeholder="Leave Blank to Scan All Planning Signals"
										/>
									</div>
									<div className="field-group">
										<label className="field-label" htmlFor="scan-region">
											Target Region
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
										<span className="field-label">Public Sources</span>
										<div className="checkbox-grid">
											{ALL_SOURCES.map((src) => {
												const isChecked = selectedSources.includes(src.id);
												return (
													<label key={src.id} className="custom-check">
														<input
															type="checkbox"
															checked={isChecked}
															onChange={() => toggleSource(src.id)}
														/>
														<span className="check-box" aria-hidden="true">
															<Check
																size={12}
																strokeWidth={3}
																className="check-glyph"
															/>
														</span>
														<span>{src.label}</span>
													</label>
												);
											})}
										</div>
									</div>
								</Tabs.Content>

								<Tabs.Content value="lookup" className="dialog-form view-stage">
									<div className="field-group">
										<label className="field-label" htmlFor="lookup-target">
											Company Domain or Name
										</label>
										<input
											id="lookup-target"
											className="text-input"
											type="text"
											value={companyTarget}
											onChange={(e) => setCompanyTarget(e.target.value)}
											placeholder="rocketlabusa.com or Saronic"
											aria-invalid={Boolean(formError) || undefined}
											aria-describedby={
												formError ? "scan-form-error" : undefined
											}
										/>
									</div>
								</Tabs.Content>

								<label className="custom-check">
									<input
										type="checkbox"
										checked={useCache}
										onChange={(e) => setUseCache(e.target.checked)}
									/>
									<span className="check-box" aria-hidden="true">
										<Check size={12} strokeWidth={3} className="check-glyph" />
									</span>
									<span>
										Reuse Cached Raw Documents for Reproducible Results
									</span>
								</label>

								{formError && (
									<div
										id="scan-form-error"
										className="error-banner"
										role="alert"
									>
										<span>{formError}</span>
									</div>
								)}

								<div className="dialog-footer">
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
										<span>
											{isRunning ? "Scanning Sources…" : "Start Scan"}
										</span>
									</button>
								</div>
							</form>
						</Tabs.Root>
					</Dialog.Content>
				</Dialog.Overlay>
			</Dialog.Portal>
		</Dialog.Root>
	);
}
