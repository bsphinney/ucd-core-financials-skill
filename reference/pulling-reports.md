# Pulling the reports

One section per report. Replace `{DEPT}` with the core's Aggie Enterprise Financial
Department code, `{PROJECT}` with its recharge project number, and `{FUNDS}` with the
fund codes in `core-config.yaml`.

Put every export, unrenamed or renamed, in one folder. The skill recognises each report by
its columns, not its file name, and finds the header row even below a block of report
parameters. Excel (.xlsx or .xls) and CSV both work.

**Access.** Aggie Enterprise reports need finance reporting access. If a report is
missing from your menu, ask your department's Security Liaison, or submit a ServiceHub
request for GL reporting access. If you would rather not pull them yourself, send the
request at the end of this page to your department finance contact.

---

## 1. GL Transaction Listing (standard export) — the most important one

**What it gives:** every journal posted to the core's funds. Every money figure (income,
expense, assessment, Sankey, per-dollar split, cost recovery, balance, forecast) comes
from it.

**What to ask for:** a GL transaction listing for Financial Department `{DEPT}`, funds
`{FUNDS}`, all accounts, every accounting period from at least two full fiscal years ago
to today, exported to Excel. The export the skill reads has columns including `Fund`,
`Account`, `Journal Name`, `Journal Accounting Date` and `Actuals`.

**Filters:** Financial Department `{DEPT}`; leave Account blank (all accounts); Fund blank
or `{FUNDS}`.

**Range:** start on 1 July so the first fiscal year is complete (Aggie Enterprise starts at
Jan-24). Re-pull the whole range each time rather than appending. If two pulls in the folder
cover the same dates, the skill uses the more recently pulled one for those dates (only for
the funds and accounts it contains) and `inventory` says so: two pulls can split the same
journals into different rows, so counting both would double the overlap. Keep filtered
one-fund or one-account pulls out of the core's folder.

**Common problems**
- *Header not on the first row.* Fine; the skill finds it.
- *Fund or account codes shown as numbers* (e.g. `12100.0`). Fine; codes are read as text.
- *A month missing.* `inventory` lists missing months in `reports-needed.md`.

**Click-path** (checked December 2026; anyone with Aggie Enterprise report access):
1. Log in at aggieenterprise.ucdavis.edu → System Logins → Finance Log In → **UC Davis SSO**.
2. Home page → **Tools** tab → **Reports and Analytics**.
3. Search **Transaction Listing** and open **UCD Transaction Listing Report**
   (`/shared/Custom/UCD/Reports/General Ledger/BIP/Reports`). It opens in a new tab.
4. **From Period:** open the list, choose *Search…*, type the first period (e.g. `Jan-24`),
   select it, OK. Leave **To Period** as *Latest Open Period*.
5. **Financial Department:** open the list, *Search…*, type `{DEPT}`, select it, move it to
   *Selected*, OK. Leave every other filter at *All* and Posting Status at *Posted*.
6. Click the Excel icon above the report → **Excel (\*.xlsx)**. A few years of a core's ledger
   takes several minutes ("Processing…") before the download starts; let it run.

The download is named `UCD Transaction Listing Report_TMPL.xlsx`. Rename it with the dates it
covers. With Claude in Chrome, Claude can do steps 2–6 once you have logged in yourself.

If you don't have report access, department finance staff pull it routinely; the request
wording at the end of this page works.

## 2. UCD Transaction Listing Report – GL and Subledger Detail (wide export)

**What it gives:** the same transactions split into individual invoice lines, with the
supplier name and line description. Used for "which companies did we pay" inside each
expense account. Optional.

**Where:** go straight to
`https://aggieenterprise.ucdavis.edu/aggie-enterprise-reports/ucd-transaction-listing-report-gl-and-subledger-detail`
and choose Run Report. (Or search Reports for "UCD Transaction Listing Report — GL and
Subledger Detail".) The official guide is ServiceHub knowledge-base article **KB0010829**;
Aggie Enterprise also runs live demo sessions.

**Filters**

| Filter | Enter |
|---|---|
| Financial Department | `{DEPT}` |
| Accounting Period | **one month per run**: the report times out on longer ranges |
| Account | blank for everything, or `52000A` (Supplies & Services) / `53000A` (Other Operating) |
| Project | `{PROJECT}` (optional) |
| Fund | blank, or `{FUNDS}` |

**Export:** Excel (.xlsx). Name files by month, e.g. `{DEPT}_2025-03.xlsx`.

**Common problems**
- *Times out.* Narrow to one month.
- *No data.* Check the department code and that the period is in the fiscal year you mean
  (July–June).
- *Can't find account 52000A.* Try `52000` without the letter, or browse the account
  hierarchy to "Supplies and Services".
- The header sits about 29 rows down, below the parameters. That is expected.

## 3. PO spend report ("UCD Comprehensive Spend Report")

**What it gives:** every purchase order line with supplier, item and charge account.
Feeds "companies paid" by account and fiscal year, supplier concentration, the PO
vs GL comparison. It is also the report that feeds **items purchased** (goods, sales tax,
freight by fiscal year) and the **price history** of each item. Optional.

**Filters:** Charge Financial Department = `{DEPT}`; PO Creation Date from the start of the
GL range to today.

**Export:** Excel. Columns the skill needs: `Supplier Name`, `Charge Account`,
`PO Line Distribution Amount`, `PO Creation Date` (and `Charge Fund` if present). For the purchases
tables it also uses `Purchase Order`, `PO Status`, `PO Line Number`, `Purchase Category`, `Item Description`,
`Supplier Item Number` (the catalog number; many exports leave it blank, and the price history then groups by
item description), `Item Qty`, `Item UoM`, `Item Unit Price`, `Tax Amount` and `PO Line Amount`. Keep every
status in the export: the skill leaves canceled purchase orders out of the purchases tables itself.

**Click-path** (**not yet checked through Claude in Chrome**; follows the GL listing's steps, so
the report's menu entry or filter names may differ slightly):
1. Log in at aggieenterprise.ucdavis.edu → System Logins → Finance Log In → **UC Davis SSO**.
2. Home page → **Tools** tab → **Reports and Analytics**.
3. Search **Comprehensive Spend** and open **UCD Comprehensive Spend Report**.
4. **Charge Financial Department:** open the list, *Search…*, type `{DEPT}`, select it, move it to
   *Selected*, OK.
5. **PO Creation Date From:** the first day of the GL range; **To:** today. Leave every other filter at *All*.
6. Click the Excel icon above the report → Excel. The file has a title and parameter block above the
   header row; the skill finds the header itself.
If a name differs on screen, say so and fix this list.

**Remember:** PO amounts are what was *ordered*. Multi-year service contracts are ordered
up front, so a PO total can be far above what has posted to the GL.

## 4. Department P&L with Balances tab

**What it gives:** the official fund balances (beginning, revenue, expense, ending) and the
starting point for the "what moved the balance" bridge. Optional.

**Where:** ask your department finance contact for the "Department P&L with the Balances
tab" for `{DEPT}`, current fiscal year to date. It is usually prepared by the department,
not pulled from a menu.

**Sign convention:** UC style, negative = surplus (credit), positive = deficit. The skill
flips the beginning balance for the bridge and says so.

## 5. GLIDE report

**What it gives:** card, travel and freight spending by category, and the vendors the cards
were used at (the merchant column, `udfString4`, on lines whose Journal Source is Concur).
Vendor (merchant) names are read; people's names are not: the cardholder and traveller columns are never read. Optional.

**Filters:** Financial Department `{DEPT}`, the same date range as the GL. The skill keeps
only rows whose Report Type is `GL Expense`.

## 6. PPMS Order details report

**What it gives:** every order line with the lab group, user, service, price, dates and
the `Fin Account`. Feeds customer mix, concentration, new vs returning labs, turnaround,
backlog, seasonality, RCCI Tables 1 and 2, and the unbilled-order check.

**Where:** log in at ppms.us/ucdavis (pick your core, then *Login with your UC Davis
credentials*). Reports → Orders → **Order details report**. Set **startdate** to the first day
you want, click **Run/refresh report**, wait for it to load, then click **Export** above the
table. Pull the full history (from the first year you want to compare, ideally five or more
years). With Claude in Chrome, Claude can do all of this once you have logged in yourself.

**Export:** the download is a CSV named `export.csv`; the skill reads CSV or Excel. Keep these columns: `Order Number`, `Group`, `User`, `Fin Account`,
`Service`, `Price`, `Date Ordered`, `Date Accepted`, `Date Completed`, `Invoiced - Y/N,`.

**Common problems**
- *All orders accepted and completed within seconds.* The core enters orders at billing
  time. Usage and revenue are fine; turnaround and backlog cannot be measured, and the
  dashboard says so. To measure them, accept orders when samples arrive and complete them
  when results go out.
- *Quotes in the export.* Orders never accepted or completed are counted separately as
  unconverted quotes, not as revenue.

## 7. PPMS Usership Summary (optional, for comparison)

PPMS's own Usership Summary can differ from the Order details totals by a few percent,
because it includes credits and adjustments that are not order lines. Pull it only if you
want to reconcile the two.

---

## 8. CoreOmics submissions export (optional)

For cores that take sample submissions through CoreOmics (ucdavis.coreomics.com).

**Unlocks:** the submissions check, `out/internal/submissions.xlsx`: each submission lined up with a
PPMS order, and the ones with no order behind them.

**Where:** log in at ucdavis.coreomics.com (Login → *Sign in with single sign on* → *UC Davis*). Pick
your core, then Core → **Submissions**. Tick **Show completed**. At the bottom of the list, click
**Export as** → **CSV**. Put the file in the core's folder.

**Matching:** CoreOmics and PPMS share no ID. The build ties each PI to a PPMS lab by name and writes
`lab_matches.csv` next to `core-config.yaml`. Fix any wrong or missing `ppms_group`, set `confirmed`
to `Y`, and build again; confirmed rows are never changed.

## Request to department finance staff

> Hi {finance contact},
>
> For our core's financial review, could you send me these exports for Financial
> Department {DEPT} (funds {FUNDS}), as Excel files?
>
> 1. A GL transaction listing, all accounts, from 1 July {start year} through today.
> 2. The UCD Comprehensive Spend Report (PO spend) for the same department and dates.
> 3. The current Department P&L, including the Balances tab.
> 4. The GLIDE report for the same dates.
> 5. If easy: the "GL and Subledger Detail" listing for a few recent months (one month
>    per run), so we can see suppliers on each expense line.
>
> Thank you!
