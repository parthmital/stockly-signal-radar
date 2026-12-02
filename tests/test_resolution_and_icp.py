"""Tests for company resolution, staffing-agency handling, and ICP filtering."""

from __future__ import annotations

from app.models import RawDocument
from app.resolution.company_resolver import (
    CompanyDirectory,
    normalize_company_name,
    resolve_staffing_client,
)
from app.resolution.icp_filter import passes_icp


def test_company_directory_merges_name_variants_and_domains() -> None:
    """ACME Mfg. Inc. and Acme Manufacturing resolve to one canonical company record."""
    assert normalize_company_name("ACME Mfg. Inc.") == normalize_company_name("Acme Manufacturing")
    directory = CompanyDirectory()
    id1, name1, dom1 = directory.resolve("ACME Mfg. Inc.", "https://www.acmemfg.com/careers")
    id2, name2, dom2 = directory.resolve("Acme Manufacturing", "")
    assert id1 == id2
    assert dom1 == "acmemfg.com"
    assert dom2 == "acmemfg.com"
    assert name1 == name2


def test_staffing_agency_drop_and_client_resolution() -> None:
    """Staffing agencies drop unless the posting names the manufacturing client."""
    unattributed = RawDocument(
        doc_id="s1",
        source_name="smartrecruiters",
        source_type="job_posting",
        company_name="TPI Staffing Inc.",
        title="Supply Chain Planner",
        body_text="Manage SAP MRP profiles for industrial clients in Arizona.",
        source_url="https://jobs.smartrecruiters.com/TPIStaffingInc/1",
        location="Tempe, AZ",
    )
    keep1, _ = resolve_staffing_client(unattributed)
    assert keep1 is False

    attributed = RawDocument(
        doc_id="s2",
        source_name="greenhouse",
        source_type="job_posting",
        company_name="Delta Staffing Solutions",
        title="Material Planner",
        body_text="On behalf of our client, Wolverine Hydraulics, prepare daily shortage reports.",
        source_url="https://boards.greenhouse.io/delta/jobs/2",
        location="Detroit, MI",
    )
    keep2, client_name = resolve_staffing_client(attributed)
    assert keep2 is True
    assert client_name == "Wolverine Hydraulics"


def test_icp_filter_enforces_us_manufacturing_and_size() -> None:
    """ICP filter rejects non-US, non-manufacturing, and out-of-band headcounts."""
    base = RawDocument(
        doc_id="i1",
        source_name="greenhouse",
        source_type="job_posting",
        company_name="Midwest Valve",
        title="Supply Planner",
        body_text="Manage assembly line inventory and supplier POs in Ohio.",
        source_url="https://boards.greenhouse.io/midwestvalve/jobs/1",
        location="Cleveland, OH",
        naics_code="332911",
        employee_estimate=450,
    )
    assert passes_icp(base, region="US") == (True, "ok")

    eu = base.model_copy(update={"location": "Munich, Germany"})
    assert passes_icp(eu, region="US") == (False, "non_us_location")

    too_big = base.model_copy(update={"employee_estimate": 25000})
    assert passes_icp(too_big, region="US") == (False, "outside_employee_band")

    saas = base.model_copy(update={"naics_code": "513210"})
    assert passes_icp(saas, region="US") == (False, "non_manufacturing")
