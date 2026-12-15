# For developers

Most people never need this page: the [README](../README.md) covers using the skill by
talking to Claude. This page is for people who want to run the steps by hand, build on the
skill's outputs, or change the code.

## Install from a terminal

```bash
git clone https://github.com/bsphinney/ucd-core-financials-skill ~/.claude/skills/ucd-core-financials
pip install -r ~/.claude/skills/ucd-core-financials/requirements.txt
```

Update with `git -C ~/.claude/skills/ucd-core-financials pull`. Needs Python 3.10+ with
pandas, openpyxl, xlrd, matplotlib, PyYAML and pypdf; missing packages are also installed on
first run. To connect Claude in Chrome from a terminal, start Claude Code with
`claude --chrome`, or type `/chrome` in a running session.

## Run the steps yourself

```bash
python run.py init      my_core/   # writes core-config.yaml
python run.py inventory my_core/   # what's here, what's missing
python run.py affiliations my_core/ # guess customer types into affiliations.csv
python run.py build     my_core/   # everything into my_core/out/
python run.py publications my_core/ # customers' papers: does each name the core? (online)
python run.py combine   a/out/benchmark.csv b/out/benchmark.csv --out comparison/
```

`python run.py build sample_data/example_core` builds the fictional "Example Core".

## Paper check commands

The later steps have Claude read papers, so the check is best run by asking Claude. By hand:

1. **Settings.** Fill in `publications:` in `core-config.yaml`
   ([reference/config.md](../reference/config.md)): `core_names`, `technique_terms`,
   `other_facilities`, and optionally `core_staff` and `core_grants`.
2. **Search.** `python run.py publications my_core/` searches Europe PMC and Crossref. The
   first run takes 15–30 minutes, and searches are cached for the rest of the calendar month
   (`--refresh` searches again now). Add `--limit 20` for a quick test on the 20 most recent labs.
3. **Read the flagged papers.** `python run.py publications my_core/ --excerpts` fetches the
   free full text of each paper that doesn't name the core and pulls out the passages that
   say where the work was done. Claude reviews them
   ([reference/paper-review.md](../reference/paper-review.md)), and a plain re-run puts the
   verdicts into the workbook. Reviews are kept, so later runs only read new papers.
4. **Check the credited papers** (needs `core_grants`):
   `python run.py publications my_core/ --methods-check` reads every paper that credits the
   core and asks whether its mass spec methods look like the core's own write-up
   ([SKILL.md](../SKILL.md), step 9).

Results go to `out/internal/publications.html` and `out/internal/publications.xlsx`.
`python sample_data/paper_check_example.py` rebuilds the example page.

## What goes online

Only `run.py publications`: it sends PI and submitter names to Europe PMC's public search and
PI names to Crossref's. `--excerpts` and `--methods-check` then download papers' free full
text by PMID or DOI. `build` never goes online.

`out/share/` and `benchmark.csv` hold no dollar amounts or names. `dashboard.html`,
`out/internal/`, `usership.xlsx`, `facts.json` and `AGENTS.md` do.

## Files other tools can rely on

Other skills read this one's outputs (for example
[ucd-core-impact](https://github.com/urikeshet/ucd-core-impact-skill)). These columns keep their
names and meaning; new columns may be added beside them, and a rename or removal will be called
out in the release notes.

| File | Stable columns |
|---|---|
| `affiliations.csv` | `group`, `affiliation`, `institution`, `college`, `department`, `confirmed` |
| `out/internal/data/orders.csv` | `order`, `group`, `user`, `service`, `price`, `ordered`, `accepted`, `completed`, `fy`, `is_revenue`, `affiliation`, `inactive` |
| `out/internal/data/purchases.csv` | `created`, `po`, `status`, `supplier`, `item`, `catalog`, `category`, `qty`, `uom`, `unit_price`, `tax`, `line_total`, `freight`, `fund`, `account` |
| `out/internal/data/price_history.csv` | `item`, `catalog`, `supplier`, `uom`, `times_ordered`, `total_qty`, `first_price`, `latest_price`, `pct_change`, `lowest`, `highest`, `last_ordered`, `flag` |
| `out/internal/data/payroll_by_cycle.csv` | `fy`, `cycle` (`monthly`, `biweekly`, `other`), `lines`, `wages`, `benefits`, `other`, `total` |
| `out/internal/data/card_vendors.csv` | `fy`, `vendor`, `charges`, `total`, `last` |
| `out/internal/publications.xlsx` | the sheets "Names the core", "Core not named", "Can't check", "Names another facility" and "Not in PubMed", each with `Lab (PPMS group)`, `Matched author`, `Published`, `Title`, `Journal`, `PMID`, `PMCID`, `Link`, `Status` |
| `core-config.yaml` | every key in [the config reference](../reference/config.md) |

`group` never carries PPMS's "(Inactive) " prefix; `inactive` says so instead.

The page's embedded explorer lines are not a stable format; read `ledger.csv` instead.

`out/AGENTS.md` and `out/internal/data/` (every ledger line and order line) are what an AI
agent reads to answer questions about the core.

## The dashboard explorer (v0.5.0)

The "Explore the ledger", pivot, statement and transactions sections are driven by ledger lines embedded in the
page, with no network call and no library.

- `core_financials/explorer.py` packs the classified ledger into `DATA.explorer`: `cols` names the columns of each
  row in `rows`; text columns are dictionary-coded (`dict.source`, `jcat`, `supplier`, `project`, `journal`,
  `desc`; index 0 is the empty string); `accounts` is `[code, description, role, category, personnel]`; also
  `funds`, `coverage` (months per fiscal year), `complete_fys`, `fy_opening`, `data_min`, `data_max`.
  The staff edition is built by the same function with `staff=True`: personnel lines become one
  `fy_total` row per fiscal year and group, and all free text is dropped.
- `assets/explorer.js` is the pure logic (dates and fiscal years, period presets, line selection, pivot,
  statement and balances, search, CSV, notes files). It has no DOM access and works in Node and the browser.
  `assets/explorer_ui.js` is the page code. `dashboard.py` inlines both into the template.
- `explorer.build_purchases(po, cfg, staff)` packs the PO spend report's order lines into `DATA.purchase_x` (`cols`,
  dictionary-coded text, `funds`, `hidden_lines`, the price-jump thresholds) with the freight and repeat-distribution
  flags that `aggie.purchases_summary` and `aggie.price_history` use, so the page's totals and By item view match
  them. `build_dashboard_data(..., po=po)` adds it; the requester is never carried. The logic is `purchaseView` and
  friends in `assets/explorer.js` (tests: `node --test tests/js/purchases.test.js`), the page code is
  `buildPurchasesView` in `assets/explorer_ui.js`.
- `query.py` is the search language in Python, used by `purchase_review.categorize` for the core's category rules. It must match
  `parseQuery` and `matchQuery` in `assets/explorer.js`; `tests/test_purchase_review.py` runs both on the same searches.
  `purchase_review.review` makes the "Check these" list. Both go into `DATA.purchase_x` and the agent files.
- `agent_file.agent_pointers` reads the file table back from AGENTS.md for the Export to Agent button; it is put in the full
  edition only (`DATA.meta.agent`), and `agentPrompt` in `assets/explorer.js` writes the prompt.
- `finance.assessment()["by_month"]` and `finance.fy_opening()` are the two figures computed in Python.
  The `project` column is read from the GL and written to `ledger.csv`.
- `assets/nav.js` is the grouped navigation as pure logic (`Nav.model`, `Nav.rank`): it decides which groups and links a
  build gets from the sections that exist, and the page code in the template draws them and orders the sections. Add
  a new section's id to a group in `Nav.GROUPS` (an unlisted one lands in "More", so it is never unreachable).
- `explorer_ui.js` builds one `#explore` panel (fund cards, period bar, tabs). Each tab draws lazily when first shown and
  again when the fund or period changes.
- `tests/test_explorer_browser.py` runs `tests/js/browser_scenario.js` in headless Chrome against the built sample (full,
  staff, and a GL-only build): navigation, each tab, month/bar/category clicks, fund cards, Analyze selection, search. It
  skips with a message when Chrome is not installed.
- Run the JavaScript tests with `node --test tests/js/explorer.test.js` (and likewise `purchases.test.js` and `panel.test.js`; name each file, as Node 24 rejects a folder; Node 18 or newer); `pytest` runs them too
  and skips with a message when Node is missing. `tests/test_explorer.py` checks the packed lines, the staff
  edition for personnel leaks, and the page size for a made-up 20,000-line ledger (under 6 MB).

## How Claude uses the skill

[SKILL.md](../SKILL.md) is the workflow Claude follows.

## Tests

```bash
pip install -r requirements.txt pytest
python -m pytest
python sample_data/generate.py   # regenerate the fictional sample
```
