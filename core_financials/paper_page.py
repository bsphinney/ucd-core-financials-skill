"""publications.html: the publications check as one self-contained web page, written next to publications.xlsx.

Everything core-specific on the page (names, staff, instruments, dates) comes from core-config.yaml; the data is
inlined, so the file opens offline and can be sent as an attachment. Contains lab and person names: internal.
"""
from __future__ import annotations

import html
import json
from datetime import date
from pathlib import Path

import pandas as pd

from . import publications as P

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "paper_check_template.html"
STATUS = {P.NAMED: "named", P.NOT_NAMED: "flag", P.CANT_CHECK: "cant", P.OTHER: "other", P.OUTSIDE: "outside"}


def _s(v) -> str:
    """Text for the page: None, NaN and NaT become ""."""
    return "" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v)


def _day(v) -> str:
    return _s(v)[:10]


def _link(v) -> str:
    v = _s(v)
    return v if v.startswith(("https://", "http://")) else ""


def _methods_code(m: str) -> str:
    if m in (P.MC_NOT, P.MC_VAGUE):
        return "not"
    return "core" if m == P.MC_CORE else "cant" if m else ""


def page_data(rows: list[dict], fu: pd.DataFrame, verdicts: dict | None = None, methods: dict | None = None,
              library: list[dict] | None = None) -> dict:
    """The page's data: one entry per (paper, lab) row, the follow-up labs, and unread papers for the library."""
    v, m = verdicts or {}, methods or {}
    cred = {id(r) for r in P.credited(rows, v)}
    papers = []
    for r in rows:
        k = P.row_key(r)
        vv, mm = v.get(k) or {}, m.get(k) or {}
        mt = _s(mm.get("methods"))
        papers.append({
            "k": k, "s": STATUS.get(r["status"], "flag"), "lab": _s(r["group"]), "who": _s(r.get("matched")),
            "d": _day(r.get("date")), "t": _s(r["title"]), "j": _s(r.get("journal")), "pmid": _s(r.get("pmid")),
            "u": _link(r.get("link")), "o": _s(r.get("lab_orders")),
            "v": _s(vv.get("verdict")), "vc": _s(vv.get("confidence")), "vw": _s(vv.get("where")),
            "ve": _s(vv.get("evidence")), "va": _s(vv.get("action")),
            "cr": id(r) in cred, "st": _s(r.get("staff")),
            "m": _methods_code(mt), "mt": mt, "md": _s(mm.get("methods_detail")),
        })
    follow = [{"lab": _s(f["group"]), "sub": _s(f.get("submitters")), "f": _day(f.get("first_order")),
               "l": _day(f.get("last_order")), "svc": _s(f.get("services"))} for f in fu.to_dict("records")]
    lib = [{"t": _s(x.get("title")), "lab": _s(x.get("lab")), "d": _day(x.get("date")), "j": _s(x.get("journal")),
            "pmid": _s(x.get("pmid")), "doi": _s(x.get("doi"))}
           for x in (library or []) if x.get("key") not in v]
    return {"papers": papers, "follow": follow, "library": lib}


def _month(d) -> str:
    return "" if not _s(d) else pd.Timestamp(d).strftime("%B %Y")


def write_page(path, rows: list[dict], fu: pd.DataFrame, s: dict, core_name: str, *, verdicts: dict | None = None,
               methods: dict | None = None, library: list[dict] | None = None, n_people: int = 0,
               orders_span=("", ""), built: date | None = None, banner: str = "") -> Path:
    """Write publications.html. `orders_span` is the first and last order date searched; `banner` is an optional
    line shown above the title (the example page uses it to say the data is simulated)."""
    s = P.settings(s)
    built = built or date.today()
    data = page_data(rows, fu, verdicts, methods, library)
    data["meta"] = {
        "core": core_name, "title": f"{core_name} paper check", "built": f"{built.day} {built:%b %Y}",
        "people": int(n_people), "from": _month(orders_span[0]), "to": _month(orders_span[1]),
        "from_date": _day(orders_span[0]), "built_date": built.isoformat(),
        "names": list(s["core_names"]), "staff": list(s["core_staff"]), "others": list(s["other_facilities"]),
        "terms": list(s["technique_terms"]), "also": list(s.get("technique_also") or []),
        "grants": [g["instrument"] for g in s["core_grants"]], "institution": s["institution"],
        "years_after": s["years_after"], "follow_years": s["follow_up_years"], "methods": bool(methods),
        "banner": banner,
    }
    # Every "<" escaped, so no text in the data (a title with "</script>" or "<!--") can end the data block early.
    blob = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    page = TEMPLATE.read_text(encoding="utf-8").replace("__TITLE__", html.escape(data["meta"]["title"])).replace("__DATA__", blob)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path
