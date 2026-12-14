import re

import yaml

from core_financials import SKILL_ROOT

SKILL = SKILL_ROOT / "SKILL.md"


def _front():
    text = SKILL.read_text()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "SKILL.md needs YAML frontmatter"
    return yaml.safe_load(m.group(1)), text


def test_frontmatter():
    fm, text = _front()
    assert fm["name"] == "ucd-core-financials"
    assert len(fm["description"]) < 1024
    for word in ["PPMS", "Aggie Enterprise", "assessment", "RCCI"]:
        assert word in fm["description"]
    assert len(text.splitlines()) < 300


def test_linked_reference_files_exist():
    _, text = _front()
    links = set(re.findall(r"\((reference/[^)]+\.md)\)", text))
    assert {"reference/pulling-reports.md", "reference/calculations.md", "reference/config.md",
            "reference/figures.md"} <= links
    for link in links:
        assert (SKILL_ROOT / link).exists(), link


def test_commands_named_exist():
    from core_financials.cli import COMMANDS
    _, text = _front()
    named = set(re.findall(r"run\.py (\w+)", text))
    assert named and named <= set(COMMANDS), named - set(COMMANDS)
    assert set(COMMANDS) <= named


def test_pull_guide_covers_every_report_with_placeholders():
    g = (SKILL_ROOT / "reference" / "pulling-reports.md").read_text()
    for heading in ["GL Transaction Listing", "GL and Subledger Detail", "PO spend report", "Department P&L",
                    "GLIDE", "PPMS Order details"]:
        assert heading in g, heading
    assert "{DEPT}" in g and "KB0010829" in g


def test_readme_credit_and_install():
    r = (SKILL_ROOT / "README.md").read_text()
    assert "Built by the UC Davis Proteomics Core (Brett Phinney)." in r
    assert ".claude/skills/ucd-core-financials" in r and "ucd-core-financials.zip" in r


def test_install_is_one_paste_into_claude_code():
    r = (SKILL_ROOT / "README.md").read_text()
    assert "Paste this into Claude Code" in r
    assert "> Install the Claude skill from https://github.com/bsphinney/ucd-core-financials-skill." in r
    assert "claude.com/download" in r
    assert 'Update the ucd-core-financials skill' in r


def test_readme_is_for_non_programmers():
    """The README is read by core directors: no commands to run by hand. Those live in docs/developers.md."""
    r = (SKILL_ROOT / "README.md").read_text(encoding="utf-8")
    for word in ["python ", "pip ", "git clone", "run.py", "```"]:
        assert word not in r, word
    for sentence in ["Help me build financial reports for our core.",
                     "Check which of our customers' papers credit our core.",
                     "## Questions you can ask afterwards"]:
        assert sentence in r, sentence
    d = (SKILL_ROOT / "docs" / "developers.md").read_text(encoding="utf-8")
    assert "python run.py build" in d and "python -m pytest" in d


def test_skill_knows_how_to_update_itself():
    _, text = _front()
    assert "git -C <skill-dir> pull --ff-only" in text
    assert "releases/latest" in text


def test_readme_explains_downloading_reports_with_chrome():
    r = (SKILL_ROOT / "README.md").read_text()
    assert "## Let Claude download the reports" in r
    assert "chromewebstore.google.com/detail/claude/" in r and "/chrome" in r
    assert "never\n   types passwords" in r or "never types passwords" in r
    _, text = _front()
    assert "Claude in Chrome" in text


def test_every_text_file_is_read_and_written_as_utf8():
    """Windows' default encoding can't hold '−', '→' or '✗' and can't read the page templates."""
    import re
    bad = []
    for p in [*(SKILL_ROOT / "core_financials").glob("*.py"), *(SKILL_ROOT / "sample_data").glob("*.py"),
              *(SKILL_ROOT / "tools").glob("*.py")]:
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\.(read_text|write_text)\(", line) and "encoding=" not in line:
                bad.append(f"{p.name}:{n}")
    assert not bad, bad


def test_pdf_reader_is_a_listed_dependency():
    assert "pypdf" in (SKILL_ROOT / "requirements.txt").read_text()
    assert '"pypdf"' in (SKILL_ROOT / "core_financials" / "cli.py").read_text()


def test_version_matches_the_release():
    import core_financials
    assert core_financials.__version__ == "0.4.0"


def test_each_new_feature_names_the_report_it_needs():
    for name in ("SKILL.md", "README.md"):
        t = (SKILL_ROOT / name).read_text(encoding="utf-8")
        assert "UCD Comprehensive Spend Report" in t, name
        assert "price history" in t and "payroll by pay cycle" in t.lower() and "card vendors" in t.lower(), name
        assert "only the GL Transaction Listing" in t, name
    g = (SKILL_ROOT / "reference" / "pulling-reports.md").read_text(encoding="utf-8")
    po = g.split("## 3. PO spend report")[1].split("## 4.")[0]
    for col in ["Item Qty", "Item UoM", "Item Unit Price", "Tax Amount", "PO Status", "Purchase Order",
                "Purchase Category", "Supplier Item Number"]:
        assert col in po, col
    assert "price history" in po and "Click-path" in po and "not yet checked" in po
    assert "checked December 2026" not in po
    glide = g.split("## 5. GLIDE report")[1].split("## 6.")[0]
    assert "people's names are not" in glide


def test_missing_report_notes_say_which_report_unlocks_what():
    from core_financials.dashboard import MISSING
    from core_financials.inventory import ADDS
    assert "Comprehensive Spend Report" in MISSING["purchases"] and "price history" in MISSING["purchases"]
    assert "vendors" in MISSING["glide"] and "price history" in ADDS["po_spend"] and "vendors" in ADDS["glide"]
