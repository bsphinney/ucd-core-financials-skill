# ucd-core-financials

A Claude skill for UC Davis core facilities that bill through **PPMS (Stratocore)** and
keep their books in **Aggie Enterprise**. You don't need to know any code: you paste a
sentence into Claude, and Claude does the work. It gets the reports it needs, then turns
them into:

- an interactive **financial dashboard** (and a staff edition without personnel detail): search every
  transaction and purchase, chart what you spent over time, sort purchases into your own categories,
  see orders worth a second look, and hand your data to an AI agent;
- **shareable figures** with no dollar amounts or names, ready for Cores Connect or campus
  meetings;
- **RCCI usership tables** (Tables 1 and 2) as an Excel workbook;
- a **paper check**: customers' papers that may use the core's data, which ones credit the
  core, and labs to follow up with;
- **answers to your questions**: once the reports are in, ask Claude things like "what are
  our biggest expenses and how do they change by year?";
- a **submissions check** for cores that use CoreOmics: each sample submission lined up with a
  PPMS order, the ones with no order behind them, and cost and revenue per sample by fiscal year;
- an **unbilled-order check**, a **year-end forecast**, a **one-page summary** built only
  from checked numbers, and a **benchmark file** for comparing cores.

Every build checks its own arithmetic and reports any check that fails.

Built by the UC Davis Proteomics Core (Brett Phinney).

## Three things to paste into Claude

First, **get Claude Code.** The easiest way is the Claude desktop app for Mac or Windows:
[claude.com/download](https://claude.com/download). Open it, sign in, and click the
**Code** tab. ([Getting started with the desktop app](https://code.claude.com/docs/en/desktop-quickstart).)
A paid Claude plan is needed.

### 1. Install the skill (once)

**Paste this into Claude Code** and press Enter:

> Install the Claude skill from https://github.com/bsphinney/ucd-core-financials-skill.
> Download it into the folder `.claude/skills/ucd-core-financials` in my home folder,
> installing git first if this computer doesn't have it. Then check that Python 3.10 or
> newer is installed and install the packages in its requirements.txt. Explain each
> step in plain words, and tell me when it's ready to use.

Claude asks before each step; click **Allow** when it does. When it says the skill is
ready, **start a new Code session**.

### 2. Make the financial report

> Help me build financial reports for our core.

Claude asks for your core's website address first. It reads the site for the core's names,
staff, services and instruments, shows you what it found, and then asks only what the site
doesn't say (such as which funds are the core's). Then it gets the reports and builds
everything.

### 3. Run the paper check

> Check which of our customers' papers credit our core.

Claude finds papers by your customers, reads the ones that don't name the core, and tells
you which labs are worth a gentle reminder. The first search takes 15 to 30 minutes.

**To update the skill later,** paste: *"Update the ucd-core-financials skill."*

**claude.ai instead of Claude Code:** download `ucd-core-financials.zip` from the
[latest release](https://github.com/bsphinney/ucd-core-financials-skill/releases/latest)
and upload it under Settings → Capabilities → Skills. Claude Code is the better fit: it
works on the files on your own computer, and your exports stay there.

## Let Claude download the reports

With the Claude in Chrome extension, Claude downloads the two reports the skill needs
for you: the **PPMS Order details** report and the **Aggie Enterprise GL Transaction
Listing**. You log in; Claude does the clicking and puts the downloads in your core's folder.

![Claude in Chrome picking the department and running the GL Transaction Listing in Aggie Enterprise](docs/images/claude_downloads_report.gif)

*Claude running the GL Transaction Listing in Aggie Enterprise. Recorded at the West Coast Metabolomics Center by Uri Keshet.*

1. **Install the extension** in Google Chrome (or Microsoft Edge):
   [Claude in the Chrome Web Store](https://chromewebstore.google.com/detail/claude/fcoeoabgfenejglbffodgkkbkcdhcgfn).
   Click **Add to Chrome**, then sign in to it with the same Claude account you use for Claude Code.
2. **Ask Claude** for the financial report (sentence 2 above), or paste: *"Download the reports
   for our core."* Claude opens PPMS and Aggie Enterprise in a Chrome window you can watch.
   If Claude says the browser isn't connected, type `/chrome` and try again.
3. **Log in yourself** when each sign-in page appears (UC Davis SSO and Duo). Claude never
   types passwords or approves Duo. Tell it when you're in.
4. **Click Allow** when Claude asks before a browser action or a download. Aggie Enterprise
   takes several minutes to produce the GL listing; leave it running.

You need your own PPMS and Aggie Enterprise report access; Claude sees only what your login
can. Both downloads were tested in December 2026. Four more Aggie Enterprise reports
(PO spend, Department P&L, GLIDE, GL and Subledger Detail) add detail; Claude can try them the
same way, but those haven't been tested. The same rules apply: you log in, Claude never types
passwords, and each download needs your OK.

**No extension, or no report access?** Claude gives you the click-by-click steps to download
the reports yourself, or a short email to send your finance staff. Both are in
[Pulling the reports](reference/pulling-reports.md).
([More about Claude in Chrome](https://code.claude.com/docs/en/chrome).)

## Which report gives you what

You don't need every report to start. Each one adds sections:

| You provide | You get |
|---|---|
| PPMS Order details only | customer figures, RCCI usership tables, the unbilled-order check, the paper check |
| GL Transaction Listing only | the financial dashboard and staff edition, "Follow the money", cost recovery, the forecast |
| Both | all of it |
| GL Transaction Listing (nothing extra) | payroll by pay cycle: monthly (salaried) and biweekly (hourly) totals, in the full dashboard only |
| UCD Comprehensive Spend Report (the PO spend report), added | companies paid for each account, items purchased with sales tax and freight, and the price history of each item |
| GLIDE report, added | card, travel and freight by category, and card vendors (where the cards were used) |

With no GL Transaction Listing there are **no money figures at all**. Claude tells you what
was skipped and which report would add it.

Payroll by pay cycle needs only the GL Transaction Listing. It shows a pay group, not a
person: the ledger has no employee names. In the price history, a change over +100% or under
-50% is marked "check unit or pack size", because a different pack size looks like a price change.

## Questions you can ask afterwards

Once the reports are built, ask Claude in plain words. For example:

**About the money**
- What are our biggest expenses, and how have they changed by year?
- What share of our costs are fixed?
- Are we on track to end the year in surplus or deficit?
- In which months was the campus assessment not 15% of external sales?

**About customers and papers**
- Which completed orders haven't been billed yet?
- Who are our ten largest customers, and how much of our revenue are they?
- Which labs are new this year, and which have stopped ordering?
- Which papers credit the core, and which labs should we remind?

The answers contain dollar amounts and lab names, so keep them inside the core.

## Finding your way around the dashboard

The page opens with a short menu in six groups, so you can jump to what you need:

- **Explore** (the gold box) opens the interactive panel described below, with a link to each of its tabs.
- **Money in and out**: the overview, where the money comes from and goes, and the top accounts.
- **Balances and outlook**: results by fiscal year and fund, balances, the forecast and cost recovery.
- **Spending detail**: purchases, suppliers, card spending, payroll by pay cycle and the campus assessment.
- **Customers**: usage, turnaround, busy months and invoices still to send.
- **Help**: the reconciliation checks and a plain-language guide to reading the page.

The group you are reading is highlighted, and a small "Menu" button in the corner takes you back to the top from anywhere. Only the groups and links for sections your reports can fill are shown.

## Digging into the numbers yourself

Directly under the checks box is **Explore your data**. It works like a pivot table, but you don't load any file: the ledger is already inside the page, and nothing is sent anywhere. Across the top are **fund cards**, one for all funds together and one for each fund, each showing its net for the chosen period (and the closing balance, where the Department P&L supports one). Click a card to look at just that fund. Under the cards pick a period with one click (the latest month, this fiscal year so far, last fiscal year, the last 12 months, all time, or any single fiscal year) or type From and To dates. A year with fewer than twelve months of data is marked "(partial)", and the page warns you if you compare a partial year with a full one. The bar stays at the top of your screen while you scroll through Explore.

Below it are tabs: **Statement**, **Transactions**, **Analyze**, **Purchases** (when you added the PO spend report) and **Assessment by month**. The search box at the top follows the tab you are on, and "Download CSV" and "Print or save as PDF" act on the tab you are looking at. The web address remembers the tab, fund, period and your Analyze choices, so you can bookmark a view.

![The Purchases tab of Explore, by category, made from invented data](docs/images/explore_purchases.png)

Some things to try:

- **See where the money went.** On the Statement tab, look at the chart of money in and money out by month. Click a month, a bar or a category and you land on the Transactions tab with exactly those lines, and a "Showing: ..." tag you can clear with the cross.
- **Group it your way.** On the Analyze tab choose what to group by and split by; the table redraws at once, with a trend line for each row. Click a row to see its lines, tick a few rows to add them up, or open "Category vs a year earlier" to see what changed (and what is new). Below the table are your recurring charges and the largest single charges. Tick "Percentages only" and every figure becomes a share, with no dollar amount anywhere.
- **Search for a single supply and see every time you bought it.** On the Purchases tab type a product, catalog number, supplier, PO number, purchase category or account. Choose "Every order line" to see each purchase, "By item" to see what you paid over time (click an item to list every order of it), or "By supplier" to see what you spent with each company. The totals and the bar chart above the table change with your search, so you can see what you spent on it by month, fiscal quarter or fiscal year.
- **Find charges from other campus units.** "Charges from campus units" lists every UC Davis unit that bills your core: computing, the library, shipping, card processing and more. These come with no purchase order, so they are easy to miss. New ones, increases and ones nobody can identify are marked, and a click shows every charge.
- **Sort purchases your way.** Choose "By category" on the Purchases tab. Give Claude rules such as "anything with trypsin or pepsin is Enzymes" (they go in `purchase_categories` in your settings file) and the table and bars use your categories; what no rule matches stays visible as "Uncategorized".
- **Check these.** A short list on the Purchases tab of orders worth a second look: software or contracts charged to lab supplies, possible duplicate orders, and purchase orders open for more than six months. They are questions, not errors; tick each one once you have checked it.
- **Find one payment.** On the Transactions tab type several words (all must match). A bar chart shows the matching lines over time.
- **Combine words.** On both tabs you can write `pepsin OR trypsin`, `tips NOT filter`, `(tips OR plates) acme`, or put an exact phrase in quotes. A minus sign before a word also leaves it out.
- **Ask an AI agent.** "Export → Agent" next to "Download CSV" saves a prompt that says where your data files are and what you are looking at, plus your question. Give it to an agent that can open files on your computer. The staff edition's prompt points only to the staff edition.

You can add a note to any line or rename a vendor; **notes and renames are saved in this browser only**, not in the file, so use "Export notes" in the Notes menu to keep a copy or move them to another computer. The staff edition shows personnel only as yearly totals, with no line descriptions or vendor names, and its fund cards show net before personnel costs.

## What the financial report looks like

These figures are from a fictional "Example Core" that comes with the skill. Every number
and name in it is made up.

![Follow the money](docs/images/sankey_share.png)
![Where each dollar goes](docs/images/per_dollar.png)
![Customer mix](docs/images/customer_mix.png)

## What the paper check gives you

It finds papers by your customers (a lab's PI, or a submitter from the lab) published while
they used the core, and checks whether each one credits the core. Claude proposes the core's
names, staff and instrument grants from your website, and you confirm them. It then searches
Europe PMC (all of PubMed plus open-access full text) and Crossref, and reads the free full
text of each paper that doesn't name the core.

The results come as **one web page** that goes from every paper found down to the few worth
raising with a lab. It's a single file that opens offline.
[**See an example**](https://htmlpreview.github.io/?https://github.com/bsphinney/ucd-core-financials-skill/blob/main/docs/paper-check-example.html)
made from simulated data for a fictional "Example Proteomics Core": every lab, person, paper
and journal in it is made up.

![The paper check page, made from simulated data](docs/images/paper_check.png)

The same results also come as an **Excel workbook**, one sheet per group:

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
universities' cores, which is why the reading step matters. Papers with no free full text
are listed for reading through the library. Publisher sites block automated reading, and
the tool never tries to get past their bot checks.

## Privacy

- Everything runs on your own computer, on files you export. The one exception is the paper
  check, which sends PI and submitter names to Europe PMC's public search and PI names to
  Crossref's, then downloads papers' free full text. Claude asks before it starts. Building
  the financial report never goes online.
- The figures in the `share` folder and the benchmark file contain percentages, ratios,
  counts and days only: no dollar amounts, no lab, PI or person names.
- The dashboard, the `internal` folder, the usership workbook and the paper check results
  contain dollar amounts and lab names. Keep them inside the core and its finance staff.
- The staff edition removes individual salary and benefit accounts, the payroll by pay
  cycle table, and every line description, vendor and journal name from the ledger explorer. Purchases are not personnel data, so the staff edition
  keeps the purchases search (without the person who requested each order, which no edition carries).
- Cardholder and traveller names in the GLIDE report are never read. Card vendors come from
  the merchant column only.
- **Keep your core's folder somewhere safe and backed up.** It holds your exports, your
  settings and, after a paper check, hours of paper reviews. Don't put it in a temporary
  folder or a public repository.

## Presentations

- Cores Connect, 3 December 2026, "What a core can learn from its own exports":
  [PDF](docs/presentations/2026-12-03_Cores_Connect_Who_Credits_the_Core.pdf) ·
  [PowerPoint](docs/presentations/2026-12-03_Cores_Connect_Who_Credits_the_Core.pptx).
  The financial figures are from a fictional core; the paper results are the UC Davis
  Proteomics Core's own counts and percentages, with no lab names.

## More detail

- [Pulling the reports](reference/pulling-reports.md): click-by-click steps for each report
- [How every figure is calculated](reference/calculations.md)
- [The settings file](reference/config.md)
- [Figure catalog](reference/figures.md)
- [For developers](docs/developers.md): running the steps by hand, the files other tools
  can rely on, and the tests

MIT licence. Chart.js and its plugins are bundled under their own MIT licences
(`assets/vendor/LICENSES.md`).
