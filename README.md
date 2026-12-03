# ucd-core-financials

A Claude skill for UC Davis core facilities that bill through **PPMS (Stratocore)** and
keep their books in **Aggie Enterprise**. It tells a core exactly which reports to pull
and how, then turns those exports into:

- an interactive, self-contained **financial dashboard** (and a staff edition without
  personnel detail);
- **shareable figures** with no dollar amounts or names, ready for Cores Connect or campus
  meetings;
- **RCCI usership tables** (Tables 1 and 2) as an Excel workbook;
- a **publications check**: customers' papers that may use the core's data, which ones
  name the core, and labs to follow up with;
- an **`AGENTS.md` file and tidy data tables** (every ledger line and order line), so you can
  point an AI agent at the output folder and ask questions such as "what are our biggest
  expenses and how do they change by year?" or "what share of our costs are fixed?";
- a **submissions check** for cores that use CoreOmics: each sample submission lined up with a
  PPMS order, the ones with no order behind them, and cost and revenue per sample by fiscal year;
- an **unbilled-order check**, a **year-end forecast**, a **one-page summary** built only
  from checked numbers, and a **benchmark file** for comparing cores.

Every build reconciles its own arithmetic and reports any check that fails.

Built by the UC Davis Proteomics Core (Brett Phinney).

## Install

You don't need to know any code. Claude installs the skill for you.

1. **Get Claude Code.** The easiest way is the Claude desktop app for Mac or Windows:
   [claude.com/download](https://claude.com/download). Open it, sign in, and click the
   **Code** tab. ([Getting started with the desktop app](https://code.claude.com/docs/en/desktop-quickstart).)
   A paid Claude plan is needed.
2. **Paste this into Claude Code** and press Enter:

   > Install the Claude skill from https://github.com/bsphinney/ucd-core-financials-skill.
   > Download it into the folder `.claude/skills/ucd-core-financials` in my home folder,
   > installing git first if this computer doesn't have it. Then check that Python 3.10 or
   > newer is installed and install the packages in its requirements.txt. Explain each
   > step in plain words, and tell me when it's ready to use.

   Claude asks before it runs each command; click **Allow** when it does.
3. **Start a new session** (in the desktop app, start a new Code session; in a terminal,
   quit and type `claude` again). Then ask: *"Help me build financial reports for our core."*

**To update later,** tell Claude Code: *"Update the ucd-core-financials skill."*

<details><summary>If you prefer the terminal</summary>

```bash
git clone https://github.com/bsphinney/ucd-core-financials-skill ~/.claude/skills/ucd-core-financials
pip install -r ~/.claude/skills/ucd-core-financials/requirements.txt
```

Update with `git -C ~/.claude/skills/ucd-core-financials pull`. Needs Python 3.10+ with
pandas, openpyxl, xlrd, matplotlib, PyYAML and pypdf; missing packages are also installed on
first run.

</details>

**claude.ai instead of Claude Code:** download `ucd-core-financials.zip` from the
[latest release](https://github.com/bsphinney/ucd-core-financials-skill/releases/latest)
and upload it under Settings → Capabilities → Skills. Claude Code is the better fit: it
works on the files on your own computer, and your exports stay there.

## Let Claude download the reports (optional)

With the Claude in Chrome extension, Claude Code downloads the two reports the skill needs
for you: the **PPMS Order details** report and the **Aggie Enterprise GL Transaction
Listing**. You log in; Claude does the clicking and files the downloads in your core's folder.

1. **Install the extension** in Google Chrome (or Microsoft Edge):
   [Claude in the Chrome Web Store](https://chromewebstore.google.com/detail/claude/fcoeoabgfenejglbffodgkkbkcdhcgfn).
   Click **Add to Chrome**, then sign in to it with the same Claude account you use for Claude Code.
2. **Connect it.** In the desktop app, nothing more is needed. In a terminal, start Claude Code
   with `claude --chrome`, or type `/chrome` in a running session.
3. **Ask:** *"Download the reports for our core."* Claude opens PPMS and Aggie Enterprise in
   a Chrome window you can watch.
4. **Log in yourself** when each sign-in page appears (UC Davis SSO and Duo). Claude never
   types passwords or approves Duo. Tell it when you're in.
5. **Click Allow** when Claude asks before a browser action or a download. Aggie Enterprise
   takes several minutes to produce the GL listing; leave it running.

You need your own PPMS and Aggie Enterprise report access; Claude sees only what your login
can. Both downloads were tested in December 2026. The four optional Aggie Enterprise reports
(PO spend, Department P&L, GLIDE, GL and Subledger Detail) add detail; Claude can try them the
same way from the steps in [reference/pulling-reports.md](reference/pulling-reports.md), but
those haven't been tested. No extension? Download the reports yourself with the same guide, or
send your finance staff the email in it. ([More about Claude in Chrome](https://code.claude.com/docs/en/chrome).)

## Use

Ask Claude something like *"Help me build financial reports for our core"* and it will
walk you through it. Give it your core's website address first: Claude reads the site for
the core's names, staff, services, instruments and acknowledgment wording, shows you what it
found, and then asks only what the site doesn't say (such as which funds are the core's).

Or run the steps yourself:

```bash
python run.py init      my_core/   # writes core-config.yaml
python run.py inventory my_core/   # what's here, what's missing
python run.py affiliations my_core/ # guess customer types into affiliations.csv
python run.py build     my_core/   # everything into my_core/out/
python run.py publications my_core/ # customers' papers: does each name the core? (online)
python run.py combine   a/out/benchmark.csv b/out/benchmark.csv --out comparison/
```

Which reports to pull, and the email to send department finance staff if you'd rather
not pull them yourself: [reference/pulling-reports.md](reference/pulling-reports.md).

Keep each core's folder somewhere durable and backed up, outside this repository. It
holds your exports, your settings and, after a publications check, hours of paper reviews.
A temporary folder can be wiped by a restart.

## Publications check

Finds papers by your customers (a lab's PI, or a submitter from the lab) published while
they used the core, and checks whether each one credits the core. Best run by asking
Claude ("check which of our customers' papers credit the core"), because the later steps
have Claude read papers. The steps:

1. **Settings.** Claude proposes these from your core's website and you confirm them, or
   fill in `publications:` in `core-config.yaml` yourself
   ([reference/config.md](reference/config.md)):
   - `core_names`: every name the core has gone by, plus staff surnames people thank;
   - `technique_terms`: words a methods section uses when your service was used;
   - `other_facilities`: similar facilities, so papers that used them aren't flagged;
   - optionally, `core_staff` (staff surnames) and `core_grants` (each grant-funded
     instrument and the exact words of its acknowledgment).
2. **Search.** `python run.py publications my_core/` searches Europe PMC (all of PubMed
   plus open-access full text) and Crossref. The first run takes 15–30 minutes, and
   searches are cached for the rest of the calendar month (`--refresh` searches again now,
   to pick up papers published since). Add `--limit 20` for a quick test on the 20 most recent labs.
3. **Read the flagged papers.** `python run.py publications my_core/ --excerpts` fetches
   the free full text of each paper that doesn't name the core and pulls out the passages
   that say where the work was done. Claude reviews them
   ([reference/paper-review.md](reference/paper-review.md)), and a plain re-run puts the
   verdicts into the workbook. Reviews are kept, so later runs only read new papers.
4. **Check the credited papers** (needs `core_grants`):
   `python run.py publications my_core/ --methods-check` reads every paper that credits the
   core and asks whether its mass spec methods look like the core's own write-up. Claude
   reviews these too ([SKILL.md](SKILL.md), step 9).

The results are written twice, to the same folder.

**`out/internal/publications.html`** is one web page. It goes from every paper found down to
the few worth raising with a lab, then shows the credited papers with their co-author and
methods checks, then searchable lists. It's a single file that opens offline, so it can be
emailed. [**See an example**](https://htmlpreview.github.io/?https://github.com/bsphinney/ucd-core-financials-skill/blob/main/docs/paper-check-example.html)
made from simulated data for a fictional "Example Proteomics Core": every lab, person, paper
and journal in it is made up (`python sample_data/paper_check_example.py` rebuilds it).

![The paper check page, made from simulated data](docs/images/paper_check.png)

**`out/internal/publications.xlsx`** has the same results as sheets:

| Sheet | What's in it |
|---|---|
| Names the core | Papers that credit the core, for annual and RCCI reports |
| Core not named | Full text checked; none of the core's names found |
| Ask the lab | After review: papers that most likely used the core without crediting it |
| Names another facility | The work was done elsewhere |
| Can't check | Only the abstract is free, so someone must read the paper |
| Not in PubMed | Papers only Crossref has |
| Credited, no staff author | Papers that credit the core with no staff member among the authors |
| Methods not the core's | Credited papers whose mass spec methods plainly weren't written by the core |
| Follow up | Labs with recent orders and no paper yet |

Every call is a judgment from the paper's text. Read a paper's methods yourself before
writing to a lab, and say "core not named" rather than "didn't acknowledge": the lab may
have used another facility. Generic names such as "Proteomics Core" also match other
universities' cores, which is why the review step matters. Papers with no free full text
are listed for reading through the library. Publisher sites block automated reading, and
the tool never tries to get past their bot checks.

## Worked example

`sample_data/example_core/` is a fictional "Example Core". Every number and name
in it is made up.

```bash
python run.py build sample_data/example_core
```

![Follow the money](docs/images/sankey_share.png)
![Where each dollar goes](docs/images/per_dollar.png)
![Customer mix](docs/images/customer_mix.png)

## Privacy

- Everything runs locally on files you export. The one exception is `run.py publications`,
  which sends PI and submitter names to Europe PMC's public search and PI names to Crossref's.
  `--excerpts` and `--methods-check` then download papers' free full text by PMID or DOI.
  `build` never goes online.
- `out/share/` and `benchmark.csv` contain percentages, ratios, counts and days only:
  no dollar amounts, no lab, PI or person names.
- `dashboard.html`, `out/internal/` (including `publications.xlsx` and `publications.html`), `usership.xlsx`, `facts.json` and `AGENTS.md` contain dollar
  amounts and lab names. Keep them inside the core and its finance staff.
- The staff edition removes individual salary and benefit accounts.
- GLIDE cardholder and traveller names are never read.
- Don't commit your own exports or outputs to a public repository.

## Which report gives you what

You don't need every report to start. Each one adds sections:

| You provide | You get |
|---|---|
| PPMS Order details only | customer figures, RCCI usership tables, the unbilled-order check, the publications check |
| GL Transaction Listing only | the financial dashboard and staff edition, "Follow the money", cost recovery, the forecast |
| Both | all of it |

With no GL Transaction Listing there are **no money figures at all**. The build lists what it
skipped and which report would add it.

## Files other tools can rely on

Other skills read this one's outputs (for example
[ucd-core-impact](https://github.com/urikeshet/ucd-core-impact-skill)). These columns keep their
names and meaning; new columns may be added beside them, and a rename or removal will be called
out in the release notes.

| File | Stable columns |
|---|---|
| `affiliations.csv` | `group`, `affiliation`, `institution`, `college`, `department`, `confirmed` |
| `out/internal/data/orders.csv` | `order`, `group`, `user`, `service`, `price`, `ordered`, `accepted`, `completed`, `fy`, `is_revenue`, `affiliation`, `inactive` |
| `out/internal/publications.xlsx` | the sheets "Names the core", "Core not named", "Can't check", "Names another facility" and "Not in PubMed", each with `Lab (PPMS group)`, `Matched author`, `Published`, `Title`, `Journal`, `PMID`, `PMCID`, `Link`, `Status` |
| `core-config.yaml` | every key in [the config reference](reference/config.md) |

`group` never carries PPMS's "(Inactive) " prefix; `inactive` says so instead.

## Documentation

- [SKILL.md](SKILL.md): the workflow Claude follows
- [Pulling the reports](reference/pulling-reports.md)
- [How every figure is calculated](reference/calculations.md)
- [core-config.yaml](reference/config.md)
- [Figure catalog](reference/figures.md)

## Development

```bash
pip install -r requirements.txt pytest
python -m pytest
python sample_data/generate.py   # regenerate the fictional sample
```

MIT licence. Chart.js and its plugins are bundled under their own MIT licences
(`assets/vendor/LICENSES.md`).
