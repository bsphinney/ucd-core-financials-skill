"""Single-file interactive HTML dashboard (and the staff edition with personnel detail removed)."""
from __future__ import annotations

import copy
import json
import re
from datetime import date
from pathlib import Path

from . import SKILL_ROOT, __version__
from .explorer import build_explorer, build_purchases

TEMPLATE = SKILL_ROOT / "assets" / "dashboard_template.html"
VENDOR = [SKILL_ROOT / "assets" / "vendor" / n for n in
          ("chart.umd.min.js", "chartjs-chart-treemap.min.js", "chartjs-chart-sankey.min.js")]
EXPLORER_JS = SKILL_ROOT / "assets" / "explorer.js"         # pure logic: periods, pivots, search, CSV (tested in Node)
NAV_JS = SKILL_ROOT / "assets" / "nav.js"                  # pure logic: grouped navigation (tested in Node)
EXPLORER_UI = SKILL_ROOT / "assets" / "explorer_ui.js"      # the page sections that use it

MISSING = {
    "gl": "Add the GL Transaction Listing to see income, expenses, the campus assessment and the money flow.",
    "po": "Add the PO spend report (UCD Comprehensive Spend Report) to see which companies were paid for each expense account.",
    "pnl": "Add the Department P&L (Balances tab) to see official fund balances.",
    "glide": "Add the GLIDE report to see card, travel and freight spending and the vendors the cards were used at.",
    "purchases": "Add the PO spend report (UCD Comprehensive Spend Report) to see items purchased, sales tax, freight and price history.",
    "ppms": "Add the PPMS Order details report to see customers, turnaround, backlog and unbilled orders.",
}


def _personnel(code: str, prefixes) -> bool:
    return str(code).startswith(tuple(prefixes))


def _redact_fin(fin: dict, cfg) -> dict:
    fin = copy.deepcopy(fin)
    pre = cfg.personnel_prefixes
    pers_groups = {g["name"] for g in cfg.coa["expense_groups"] if g.get("personnel")}
    for g in fin["expense_groups"]:
        if g["name"] in pers_groups or any(_personnel(a["account"], pre) for a in g["accounts"]):
            g["accounts"] = [a for a in g["accounts"] if not _personnel(a["account"], pre)]
    fin["account_details"] = {a: d for a, d in fin["account_details"].items() if not _personnel(a, pre)}
    # Transaction lines can name people (travel reimbursements, card holders): yearly totals only.
    for d in fin["account_details"].values():
        d["transactions"], d["subledger"] = [], []
    top = [r for r in fin["top_expense"] if not _personnel(r["account"], pre)]
    for g in fin["expense_groups"]:
        if g["name"] in pers_groups:
            top.append({"account": "", "desc": f"{g['name']} (all personnel accounts combined)",
                        "group": g["name"], "amount": g["amount"], "aggregate": True})
    fin["top_expense"] = sorted(top, key=lambda r: -r["amount"])
    return fin


def build_dashboard_data(fin, use, aggie: dict, checks, cfg, staff: bool, gl=None, po=None, agent=None) -> dict:
    """Everything the page shows. Pass `gl` (the classified ledger) to add the explorer's line data.

    agent: {folder, files} from agent_file.agent_pointers, for the Export to Agent button. Never put in the staff
    edition, whose readers must not be pointed at the internal tables."""
    aggie = copy.deepcopy(aggie or {})
    use = copy.deepcopy(use) if use else None
    if staff and fin:
        fin = _redact_fin(fin, cfg)
        pre = cfg.personnel_prefixes
        if "suppliers_by_account" in aggie:
            aggie["suppliers_by_account"] = {a: v for a, v in aggie["suppliers_by_account"].items()
                                             if not _personnel(a, pre)}
        if "po_vs_gl" in aggie:
            aggie["po_vs_gl"] = [r for r in aggie["po_vs_gl"] if not _personnel(r["account"], pre)]
    if staff:
        # Pay-group payroll totals are salary-level detail, like the personnel accounts above.
        aggie.pop("payroll_by_cycle", None)
    if staff and use:
        use["unbilled"] = None
    from . import campus_charges
    ch = campus_charges.summarize(campus_charges.find(gl, cfg), gl, staff) if gl is not None and len(gl) else None
    if ch:
        aggie["campus_charges"] = ch
    missing = {}
    if not fin:
        missing["gl"] = MISSING["gl"]
    if not aggie.get("suppliers_by_account"):
        missing["po"] = MISSING["po"]
    if not aggie.get("purchases"):
        missing["purchases"] = MISSING["purchases"]
    if not aggie.get("balances"):
        missing["pnl"] = MISSING["pnl"]
    if not aggie.get("glide"):
        missing["glide"] = MISSING["glide"]
    if not use:
        missing["ppms"] = MISSING["ppms"]
    explorer = build_explorer(gl, cfg, fin, staff) if gl is not None and fin else None
    return {
        "explorer": explorer,
        "purchase_x": build_purchases(po, cfg, staff),
        "meta": {"core_name": cfg.core_name, "short_name": cfg.short_name, "generated": date.today().isoformat(),
                 "staff": staff, "version": __version__, "brand": cfg.brand,
                 "assessment_note": cfg.assessment_note,
                 "funds": {k: v.get("label", k) for k, v in cfg.funds.items()},
                 "rate": cfg.coa.get("assessment_rate"),
                 **({"agent": agent} if agent and not staff else {})},
        "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail, "kind": c.kind} for c in checks],
        "fin": fin,
        "use": use,
        "aggie": aggie,
        "missing": missing,
    }


def _vendor_js() -> str:
    parts = []
    for p in VENDOR:
        js = re.sub(r"//# sourceMappingURL=\S+", "", p.read_text(encoding="utf-8"))
        parts.append(f"<script>\n{js}\n</script>")
    return "\n".join(parts)


def _json(obj) -> str:
    """JSON for inside a <script>. Every '<' is escaped so ledger text such as '</script>' or '<!--' can never end
    or confuse the script block."""
    s = json.dumps(obj, default=str, separators=(",", ":"))
    return s.replace("<", "\\u003c")


def _page_data(data: dict) -> dict:
    """The data embedded in the page. The explorer holds every ledger line once, so the per-account copies of
    the same lines are dropped and the account pop-up reads them from the explorer."""
    if not data.get("explorer") or not data.get("fin"):
        return data
    data = {**data, "fin": {**data["fin"]}}
    data["fin"]["account_details"] = {a: {**d, "transactions": []} for a, d in data["fin"]["account_details"].items()}
    return data


def write_dashboard(data: dict, cfg, out_path) -> Path:
    html = TEMPLATE.read_text(encoding="utf-8")
    title = f"{cfg.core_name} — Financial Dashboard" + (" (Staff Edition)" if data["meta"]["staff"] else "")
    html = html.replace("__TITLE__", title.replace("<", "&lt;"))
    html = html.replace("<!--__VENDOR__-->", _vendor_js())
    html = html.replace("<!--__EXPLORER__-->", f"<script>\n{EXPLORER_JS.read_text(encoding='utf-8')}\n{NAV_JS.read_text(encoding='utf-8')}\n</script>")
    html = html.replace("/*__EXPLORER_UI__*/", EXPLORER_UI.read_text(encoding="utf-8"))
    html = html.replace("/*__DATA__*/", f"const DATA = {_json(_page_data(data))};\n")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out
