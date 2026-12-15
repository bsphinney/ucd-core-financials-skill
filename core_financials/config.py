"""Per-core settings (core-config.yaml) merged with campus-wide defaults."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from . import SKILL_ROOT
from .io_util import norm_code

COA_PATH = SKILL_ROOT / "reference" / "ucd-chart-of-accounts.yaml"
DEFAULT_PERSONNEL = ["50"]  # every 50xxxx account is compensation or benefits
DEFAULT_BRAND = {"primary": "#022851", "accent": "#FFBF00"}
FUND_ROLE_GUESS = {"12100": "operating", "16200": "reserve", "13U00": "general", "13U20": "workshop"}


@dataclass
class Config:
    core_name: str
    short_name: str = ""
    financial_department: str = ""
    project: str = ""
    funds: dict = field(default_factory=dict)
    personnel_prefixes: list = field(default_factory=lambda: list(DEFAULT_PERSONNEL))
    brand: dict = field(default_factory=lambda: dict(DEFAULT_BRAND))
    rcci_window: tuple | None = None
    assessment_note: str | None = None
    coa: dict = field(default_factory=dict)
    publications: dict = field(default_factory=dict)
    paid_staff: int | None = None
    fixed_costs: dict | None = None  # {"groups": [...], "accounts": [...]}; None = personnel groups
    submissions: dict = field(default_factory=lambda: {"other_services": [], "cost_share": None})
    purchase_categories: list = field(default_factory=list)  # [{"name": ..., "match": search text}], first match wins
    campus_charge_providers: list = field(default_factory=list)  # same rules: names for internal charges from campus units
    campus_charge_types: list = field(default_factory=list)  # same rules: what an internal charge is for


def load_coa(overrides: dict | None = None) -> dict:
    coa = yaml.safe_load(COA_PATH.read_text(encoding="utf-8"))
    coa = copy.deepcopy(coa)
    for k, v in (overrides or {}).items():
        coa[k] = v
    # Codes typed without quotes arrive as numbers; every code must be text to match the ledger.
    for k in ("assessment_accounts", "contra_accounts", "carryforward_accounts", "earned_revenue_accounts"):
        coa[k] = [norm_code(c) for c in coa.get(k, [])]
    coa["external_sales_account"] = norm_code(coa.get("external_sales_account", ""))
    for grp in ("revenue_groups", "expense_groups"):
        for g in coa.get(grp, []):
            for f in ("accounts", "prefixes"):
                if f in g:
                    g[f] = [norm_code(c) for c in g[f]]
    return coa


def _as_date(v):
    if v is None or isinstance(v, date):
        return v
    return date.fromisoformat(str(v))


def _pub_settings(raw, name):
    from .publications import settings
    return settings(raw, name)


def _fixed(raw):
    if not isinstance(raw, dict):
        return None
    return {k: [str(x).strip() for x in raw.get(k) or []] for k in ("groups", "accounts")}


def _submissions(raw):
    raw = raw if isinstance(raw, dict) else {}
    share = raw.get("cost_share")
    return {"other_services": [str(x).strip() for x in raw.get("other_services") or []],
            "cost_share": min(max(float(share), 0.0), 1.0) if share is not None else None}


def _rules(raw, key="purchase_categories") -> list:
    """Rules as [{name, match}]. A rule with no name or nothing to search for is a typing mistake: say which one."""
    from .query import parse
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError(f"{key} in core-config.yaml must be a list of {{name, match}} rules; see reference/config.md.")
    out = []
    for n, r in enumerate(raw, 1):
        name = str(r.get("name") or "").strip() if isinstance(r, dict) else ""
        match = str(r.get("match") or "").strip() if isinstance(r, dict) else ""
        if not name or parse(match) is None:
            raise ValueError(f"{key} rule {n} in core-config.yaml needs a name and a match, "
                             'for example {name: "Columns", match: "column NOT holder"}.')
        out.append({"name": name, "match": match})
    return out


def load_config(path) -> Config:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    funds = {}
    for code, info in (raw.get("funds") or {}).items():
        code = str(code).strip()
        info = dict(info or {})
        info.setdefault("label", code)
        info.setdefault("role", FUND_ROLE_GUESS.get(code, "other"))
        funds[code] = info
    window = raw.get("rcci_window")
    if window:
        window = (_as_date(window.get("start")), _as_date(window.get("end")))
    name = str(raw.get("core_name") or "Core Facility")
    return Config(
        core_name=name,
        short_name=str(raw.get("short_name") or name),
        financial_department=str(raw.get("financial_department") or ""),
        project=str(raw.get("project") or ""),
        funds=funds,
        personnel_prefixes=[str(p) for p in raw.get("personnel_prefixes") or DEFAULT_PERSONNEL],
        brand={**DEFAULT_BRAND, **(raw.get("brand") or {})},
        rcci_window=window,
        assessment_note=raw.get("assessment_note"),
        coa=load_coa(raw.get("coa_overrides")),
        paid_staff=int(raw["paid_staff"]) if raw.get("paid_staff") is not None else None,
        fixed_costs=_fixed(raw.get("fixed_costs")),
        submissions=_submissions(raw.get("submissions")),
        purchase_categories=_rules(raw.get("purchase_categories")),
        campus_charge_providers=_rules(raw.get("campus_charge_providers"), "campus_charge_providers"),
        campus_charge_types=_rules(raw.get("campus_charge_types"), "campus_charge_types"),
        publications=_pub_settings(raw.get("publications"), name),
    )


TEMPLATE = """# core-config.yaml - settings for one core. Claude fills this in with you during setup.
core_name: "{core_name}"          # full name, used in titles and footers
short_name: "{short_name}"        # short name for the Sankey centre node
financial_department: "{dept}"    # Aggie Enterprise Financial Department code
project: "{project}"              # recharge project number (optional)

# Funds to analyse. role: operating | reserve | general | workshop | other
funds:
{funds}
# Paid staff (FTE heads). With 2 or fewer, no staff edition is built: its yearly personnel
# totals would reveal individual pay.
paid_staff: null

# Account-code prefixes that are personnel (removed in the staff edition)
personnel_prefixes: ["50"]

brand: {{primary: "#022851", accent: "#FFBF00"}}

# Date window for the RCCI usership tables
rcci_window: {{start: "{win_start}", end: "{win_end}"}}

# Optional: your own wording for the campus assessment panel (default is neutral)
# Which expenses count as fixed (for "what share of our costs are fixed?"). Expense groups, plus single
# accounts by number or name. null = the personnel groups only.
fixed_costs: null

# Only with a CoreOmics export, for cost and revenue per sample. other_services: PPMS services whose
# samples never come through CoreOmics (text found in the service name). cost_share: the share of
# expenses that belongs to submitted-sample work (0 to 1); null = its share of PPMS revenue.
submissions: {{other_services: [], cost_share: null}}

# Your own purchase categories, for the Purchases tab (needs the PO spend report). Each rule is a name and a
# search, written as in the dashboard's search box. The first rule that matches an order line wins; freight is
# sorted for you; the rest shows as Uncategorized. [] = use the campus purchase categories.
# Example: - {{name: "Columns", match: "column NOT holder"}}
purchase_categories: []

# Names for internal charges the dashboard lists as "Not identified" (section: Charges from other campus units).
# Same rules as above, searched in the journal text. Example: - {{name: "Glass Shop", match: "glsshp"}}
campus_charge_providers: []

# Your own types for internal charges, checked before the built-in ones (computing, shipping, courses and so on).
campus_charge_types: []

assessment_note: null

# Optional: override campus-wide defaults from reference/ucd-chart-of-accounts.yaml
coa_overrides: {{}}

# For `run.py publications` (goes online: sends author names to Europe PMC). Every name the core has
# gone by, and words that appear in a methods section when the core's service was used.
publications:
  core_names: ["{core_name}"]   # add old names and the surnames of staff people thank
  other_facilities: []    # facilities offering similar services, e.g. ["West Coast Metabolomics Center"]
  technique_terms: []     # e.g. ["mass spectrometry", "proteom*", "LC-MS/MS"] or ["confocal", "light-sheet"]
  technique_also: []      # optional: one of these must also appear, e.g. ["trypsin", "peptide*"]
  institution: "Davis"
  years_after: 3          # how long after a lab's last order a paper still counts
  follow_up_years: 3      # labs with orders this recent and no paper yet are listed to follow up
  core_staff: []          # staff surnames, to list credited papers with no staff author
  core_grants: []         # grant-funded instruments and their acknowledgments, for --methods-check (reference/config.md)
"""


def write_config_template(path, proposed_funds: dict | None = None, core_name: str = "My Core Facility",
                          dept: str = "", project: str = "") -> None:
    proposed_funds = proposed_funds or {"12100": "Sales and Services Rate Based"}
    lines = []
    for code, desc in proposed_funds.items():
        role = FUND_ROLE_GUESS.get(str(code), "other")
        lines.append(f'  "{code}": {{label: "{desc}", role: {role}}}')
    today = date.today()
    start_fy = today.year - 2 if today.month >= 7 else today.year - 3
    text = TEMPLATE.format(core_name=core_name, short_name=core_name, dept=dept, project=project,
                           funds="\n".join(lines), win_start=f"{start_fy}-07-01", win_end=today.isoformat())
    Path(path).write_text(text, encoding="utf-8")
