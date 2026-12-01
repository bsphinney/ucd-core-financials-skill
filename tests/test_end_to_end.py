import json
import shutil

import pytest

from conftest import SAMPLE
from core_financials.cli import main
from core_financials.config import load_config

OUTPUTS = ["dashboard.html", "dashboard_STAFF.html", "usership.xlsx", "benchmark.csv", "facts.json", "checks.md",
           "reports-needed.md", "share/per_dollar.png", "internal/bridge.png"]


def _copy(tmp_path, names):
    for n in names:
        shutil.copy(SAMPLE / n, tmp_path / n)
    return tmp_path


def test_build_sample_end_to_end(tmp_path, capsys):
    folder = _copy(tmp_path, [p.name for p in SAMPLE.iterdir() if p.is_file()])
    assert main(["build", str(folder)]) == 0
    for o in OUTPUTS:
        assert (folder / "out" / o).exists(), o
    assert "FAIL" not in (folder / "out" / "checks.md").read_text().replace("failed", "")
    assert (folder / "affiliations.csv").exists()
    out = capsys.readouterr().out
    assert "dashboard.html" in out


def test_build_ppms_only(tmp_path):
    folder = _copy(tmp_path, ["core-config.yaml", "ppms_order_details.xlsx"])
    assert main(["build", str(folder)]) == 0
    assert (folder / "out" / "dashboard.html").exists()
    assert (folder / "out" / "usership.xlsx").exists()
    facts = json.loads((folder / "out" / "facts.json").read_text())
    assert not [f for f in facts["facts"] if f["id"].startswith("fin.")]
    assert "GL Transaction Listing" in (folder / "out" / "reports-needed.md").read_text()


def test_build_gl_only(tmp_path):
    folder = _copy(tmp_path, ["core-config.yaml", "gl_page_2024-01_to_2026-09.xlsx"])
    assert main(["build", str(folder)]) == 0
    assert (folder / "out" / "dashboard.html").exists()
    assert not (folder / "out" / "usership.xlsx").exists()
    assert "PPMS Order details" in (folder / "out" / "reports-needed.md").read_text()


def test_build_empty_folder_exit_2(tmp_path):
    assert main(["build", str(tmp_path)]) == 2


def test_build_without_config_exit_2(tmp_path):
    _copy(tmp_path, ["ppms_order_details.xlsx"])
    assert main(["build", str(tmp_path)]) == 2


def test_init_proposes_funds_from_gl(tmp_path):
    folder = _copy(tmp_path, ["gl_page_2024-01_to_2026-09.xlsx"])
    assert main(["init", str(folder)]) == 0
    cfg = load_config(folder / "core-config.yaml")
    assert {"12100", "16200", "13U00"} <= set(cfg.funds)
    assert cfg.financial_department == "XIMG001"
    assert main(["init", str(folder)]) == 0  # second run must not overwrite
    assert load_config(folder / "core-config.yaml").financial_department == "XIMG001"


def test_inventory_and_affiliations_commands(tmp_path, capsys):
    folder = _copy(tmp_path, [p.name for p in SAMPLE.iterdir() if p.is_file()])
    assert main(["inventory", str(folder)]) == 0
    assert (folder / "out" / "reports-needed.md").exists()
    assert main(["affiliations", str(folder)]) == 0
    assert "unconfirmed" in capsys.readouterr().out.lower()


def test_combine_command(tmp_path):
    folder = _copy(tmp_path, [p.name for p in SAMPLE.iterdir() if p.is_file()])
    main(["build", str(folder)])
    b = folder / "out" / "benchmark.csv"
    assert main(["combine", str(b), str(b), "--out", str(tmp_path / "cmp")]) == 0
    assert (tmp_path / "cmp" / "benchmark_comparison.xlsx").exists()


def test_build_writes_an_agents_file_and_the_tables_it_points_to(tmp_path):
    """out/AGENTS.md tells an AI agent how to answer questions from this folder; every file it names exists."""
    import re
    import shutil
    import pandas as pd
    from core_financials.pipeline import run_build
    folder = tmp_path / "core"
    shutil.copytree("sample_data/example_core", folder, ignore=shutil.ignore_patterns("out"))
    res = run_build(folder)
    out = folder / "out"
    text = (out / "AGENTS.md").read_text(encoding="utf-8")
    assert str(out / "AGENTS.md") in res["outputs"]
    assert "Example Imaging Core" in text and "internal" in text.lower()
    named = set(re.findall(r"`([\w/.-]+\.(?:csv|json|md|xlsx|html))`", text))
    assert {"internal/data/ledger.csv", "internal/data/orders.csv", "internal/data/dashboard.json",
            "facts.json", "checks.md"} <= named
    assert all((out / n).exists() for n in named), [n for n in named if not (out / n).exists()]
    ledger = pd.read_csv(out / "internal/data/ledger.csv", dtype={"fund": str, "account": str})
    assert {"fund", "account", "date", "fy", "amount", "role", "group"} <= set(ledger.columns)
    data = json.loads((out / "internal/data/dashboard.json").read_text(encoding="utf-8"))
    assert round(ledger[ledger["role"] == "expense"]["amount"].sum(), 2) == round(data["fin"]["expense_total"], 2)
    assert data["meta"]["staff"] is False
    orders = pd.read_csv(out / "internal/data/orders.csv")
    assert {"order", "group", "price", "ordered", "fy", "is_revenue", "affiliation"} <= set(orders.columns)


def test_fixed_costs_setting_marks_ledger_lines_and_is_spelled_out_for_agents(tmp_path):
    """'Percent fixed' must come out the same every time: the list is a setting, not an agent's guess."""
    import shutil
    import pandas as pd
    from core_financials.pipeline import run_build
    folder = tmp_path / "core"
    shutil.copytree("sample_data/example_core", folder, ignore=shutil.ignore_patterns("out"))
    run_build(folder)
    led = pd.read_csv(folder / "out/internal/data/ledger.csv", dtype=str)
    exp = led[led["role"] == "expense"]
    personnel = exp["group"].isin(["Salaries & Wages", "Benefits", "Other Personnel"])
    assert (exp["fixed"] == "True").equals(personnel)            # default: personnel only
    assert set(led[led["role"] != "expense"]["fixed"]) <= {"False"}
    other = exp[~personnel]["account_desc"].iloc[0]
    with open(folder / "core-config.yaml", "a", encoding="utf-8") as f:
        f.write(f'\nfixed_costs:\n  groups: ["Salaries & Wages", "Benefits"]\n  accounts: ["{other.upper()}"]\n')
    run_build(folder)
    led = pd.read_csv(folder / "out/internal/data/ledger.csv", dtype=str)
    exp = led[led["role"] == "expense"]
    assert set(exp[exp["fixed"] == "True"]["account_desc"]) >= {other}
    assert not (exp[exp["group"] == "Other Personnel"]["fixed"] == "True").any()
    text = (folder / "out/AGENTS.md").read_text(encoding="utf-8")
    assert "`fixed`" in text and other.upper() in text and "Salaries & Wages, Benefits" in text
