# How every figure is calculated

Campus-wide defaults (account codes, groups, rate) are in
`reference/ucd-chart-of-accounts.yaml`. A core can override any of them with
`coa_overrides:` in its `core-config.yaml`.

## Reading the ledger

- Rows are kept only for the funds listed in `core-config.yaml`.
- Where two pulls of the same export cover the same dates, only the more recently pulled one
  is used for those dates (its "Date:" line, else the file's modified time), and only for the
  fund and account pairs it contains, so a narrow re-pull can't hide the rest of the ledger.
  Two pulls can split one journal into different rows, so matching rows alone would count the
  overlap twice. `inventory` lists overlapping pulls and flags a newer one that looks filtered.
  Genuinely repeated lines inside one file (two identical charges on one day) are both kept.
- When both GL exports are present, the **standard export is the ledger**. It carries
  one summary row per journal, while the wide "GL and Subledger Detail" export splits
  the same journal into invoice lines. Mixing them would double-count. Wide rows only
  supply supplier detail for each account's drill-down. A core with only wide exports
  uses them as the ledger.
- Fiscal year: July 1 – June 30, named by the year it ends (FY2026 = Jul 2025–Jun 2026).
  A fiscal year is *complete* only when all 12 months have rows.

## Sign and role of each account

The first digit of the account decides its role:

| First digit | Role | Sign in reports |
|---|---|---|
| 4, 7 | income | flipped, so revenue is positive |
| 5, and 7700xx | expense | as posted |
| 3 (300001) | carry-forward | excluded from every operating figure; listed for reference |

Special accounts override the digit rule:
- **Assessment**: 770009 and 775004 (Central Campus Income Assessment), shown as a cost.
- **Bad-debt write-offs**: 445100, reported on their own line and never added to the
  assessment.
- **Charges from other campus units**: 7700xx other than 770009 (computing, library, shipping and other recharges paid).
  Class 7, but a cost: shown as the expense group "Campus Services (UC Davis)". Set by `campus_charge_prefixes` in
  `ucd-chart-of-accounts.yaml`.
- **Payments out of a revenue account** (any other income-class account with a net
  debit): shown as a deduction, not as negative revenue.

## Core totals

- Gross revenue = sum of the revenue groups, before the assessment.
- Operating income = gross revenue − assessment − write-offs − deductions.
- Operating expense = class-5 accounts + campus charges (7700xx except 770009).
- Operating net = operating income − operating expense.
- Earned revenue = internal recharge (775000) + external sales (410000).
- Cost recovery = earned revenue ÷ operating expense, by fiscal year.

Every build checks these identities (see `checks.md`): income − expense = net; gross −
assessment − write-offs − deductions = income; Sankey inflow = outflow; expense groups
sum to expense; each group equals its accounts; PPMS revenue by year = total.

## Charges from other campus units

A ledger line counts when it is a non-personnel expense and any of these is true:
- its account is 7700xx (not 770009);
- its journal source is a campus billing system ("UCD …"), except payroll (UCPath) and travel and cards (Concur);
- another department transferred the expense in (the journal category starts with that department's code, and it isn't the
  core's own department);
- it is an invoice from a UC unit.

The sender is named from the journal text with the `campus_providers` rules, after the core's own `campus_charge_providers`.
PPMS bills from another core take that core's PPMS name. Anything else is "Not identified", with the journal's own words.
The type (computing, shipping, courses and so on) comes from the `campus_charge_types` rules, after the core's own.
- *New*: first charge in the last 12 months of the ledger. Not shown when the charge goes back to the ledger's first month.
- *Regular*: billed in 4 or more of the last 12 months.
- *Up N%*: the last three monthly bills are within 5% of each other and their median is more than 5% above the median of up
  to six bills before the price changed. Bills that vary from month to month never get this mark.
- The staff edition has totals only. It merges unidentified senders into "Other campus charges" and leaves out journal text.

A charge the sender never posted, or posted to another department, can't appear here.

## Campus income assessment

- Total = accounts 770009 + 775004.
- Shown three ways: dollars per fiscal year (internal), cents per dollar of gross revenue
  (shareable), and share of external sales.
- **15% check.** For each month, the assessment *for* that month is compared with 15% of
  that month's external sales (410000), to the cent. The month comes from the journal
  name ("Campus Income Assessment - February 2024"), because campus posts each charge at
  the end of the following month; without a named month, the posting month is used.
  Months after the most recent charge are listed as "not yet charged", not as mismatches.
- **Month-by-month table** (dashboard, internal): sales month, external sales, expected (rate × sales), charged,
  difference (charged − expected, to the cent), status (matches, differs, not yet charged) and the date the charge
  was posted. The match rate above is counted from these same rows, so the two cannot disagree. A charge for a
  month with no external sales is listed and marked "differs".

## Explore your data (dashboard)

The page opens with a menu in six groups (Explore, Money in and out, Balances and outlook, Spending detail, Customers,
Help); every section on the page is in exactly one group, and only sections present in the build are linked. The Explore
panel sits under the checks box, above the full report.

- **Fund cards.** One card for all funds together and one per fund. A card's number is *net* (money in minus money out,
  carry-forward left out) for the chosen period. The closing balance is shown only on the all-funds card, and only where
  the statement rules below allow it, because the P&L balances are for all funds together. In the staff edition personnel
  exists only as yearly totals for all funds, so a single fund's card is labelled "net before personnel costs" and the
  funds do not add up to the combined figure.
- **Tabs** are Statement, Transactions, Analyze, Purchases (needs the PO spend report) and Assessment by month; one is
  visible at a time. The address records the tab, fund, period and the Analyze choices (`#explore/analyze?dim=...`), and
  the browser remembers the last tab and Analyze choices; unknown values in an address are ignored.
- **Analyze extras.** The row count beside each label is the number of ledger lines in the row. The trend is the
  chosen measure for each month of the period. Ticked rows add up to a line count and the total of the measure.
  Against a year earlier, a row with nothing in the earlier period shows "new" instead of a percentage; a rise is
  coloured as bad for costs and money out, and as good for money in and net.
  - *Recurring charges*: costs (expense accounts, positive amounts) in the period and fund, grouped by vendor (or,
    when the ledger carries no vendor names, by line description on one account), kept when charged in three or more
    different months; the typical charge is the median. The 15 with the largest totals are listed.
  - *Largest single charges*: the 15 largest single debit lines (carry-forward excluded).
  - Neither list is shown in percentages-only mode. The staff edition has no vendor names or line text, so recurring
    charges are not listed there; its largest charges show date, account and category only.

Every ledger line is embedded in the page (date, fund, account, journal source and category, supplier, project,
journal name, line description, amount), so the explorer needs no file loading. Everything below is computed in the
browser from those lines; the only figures computed in Python are the opening balances and the assessment table.

- **Period.** From and To are inclusive dates. Presets are measured from the last date in the ledger, not today:
  latest month, the month before, fiscal year to date, last fiscal year (the latest complete one), last 12 months,
  all time, and one button per fiscal year in the data. The fiscal year runs 1 July to 30 June.
- **Partial year rule.** A fiscal year with fewer than 12 months of data (a month counts if any operating-fund line
  falls in it) is labelled "(partial)". If the chosen period includes partial and full years, a one-line warning
  says not to compare them. "Same period a year earlier" shifts both dates back one year.
- **Measures.**
  - *Money out* is the gross debit side: the sum of positive-amount lines, before credits are netted. *Money in* is
    the gross credit side (negative amounts, sign flipped). *Net* is in minus out, so surplus is positive. The
    carry-forward account (300001) is left out of all three, because it is last year's balance, not activity.
  - *Operating costs, net of credits* is the repo's own expense total: the sum of amounts on class-5 accounts (the
    `expense` role), with credits such as vacation usage netted against costs. Revenue, the campus income
    assessment, bad-debt write-offs and appropriations are not included. For the whole ledger it equals "Total
    expense" in the overview; no second classification is used.
  - *Number of lines* counts ledger lines.
- **Percentages only.** Each cell is its share of its column total (in the chosen measure), so each column totals
  100%. A share is the cell divided by the column total, so a credit row in a cost column is a negative percentage. No dollar amount is written to
  the table, its drill-down (disabled) or its CSV, whose headers say "% of column".
- **Same period a year earlier.** Two columns (this period, the same dates a year before) plus Change (difference)
  and Change % (change over the earlier value; blank when the earlier value is zero; the denominator is the size of the earlier value). In percentages-only mode only
  the share points are shown.
- **Statement.** Money in, money out and net for the period and funds chosen, by month, and by category. An
  opening and closing balance are shown only when they can be supported: the opening balance is the Department
  P&L's beginning balance for the fiscal year the period starts in (rolled forward through complete years), plus the
  net of the lines between that year's start and the period's start. It is shown only for all of the core's funds
  together, only when the ledger has every month from the year's start to the end of the period, and only when no
  line in that stretch is on an account outside revenue and expense. The closing balance is the opening balance plus
  the net of the period (a period running past the last ledger date closes where the ledger ends). Otherwise the page shows in,
  out and net and says why there is no balance (no P&L loaded, a gap in the months, a partial first year, a fund filter,
  or a part-year period in the staff edition). The carry-forward account (300001) is not used as an opening balance, because its
  meaning cannot be checked from the ledger.
- **Staff edition.** Personnel lines are not embedded. Each fiscal year's personnel groups are carried as one
  yearly total per group (the same totals the staff edition shows elsewhere), all funds together, and are counted
  only when the period covers whole fiscal years; month and quarter splits show them in a "Whole-year totals"
  column. All line text (journal, description, supplier) is removed, and the vendor and pay-cycle views are
  hidden. Because personnel credits (such as vacation usage) are netted inside the yearly totals, the staff edition's
  money in and money out are each lower than the full edition's by the same amount; net is identical.
- **Vendors.** The supplier on a line comes from the GL export's supplier column, which only some exports carry
  (the wide Subledger Detail layout does; the standard transaction listing usually does not). Without it the vendor
  view shows "(no supplier named in the export)"; the PO spend report's supplier lists are separate.
- **Search purchases** (needs the PO spend report; the page carries every order line that counts, canceled purchase
  orders left out, with no requester or other person's name). Definitions are those of the yearly Purchases table:
  line total = the distribution amount, else the line amount, and it includes sales tax; sales tax counts once per
  order line even when the line has several distributions; freight = lines whose item or purchase category
  mentions freight, shipping or handling, without their tax; goods = every other line without its tax; total =
  the sum of line totals (goods + sales tax + freight). The strip above the table covers every order line that
  matches the search, in every view.
  - *Period* is the purchase order's creation date, and the fund selector uses the charge fund. "All time" has no
    lower limit, so it also includes order lines dated before the first ledger date.
  - *Search* uses the same rules as the transactions grid (all words must match; AND, OR, NOT in any
    case, brackets, "exact phrase", and -word for NOT word; AND binds tighter than OR) over item, catalog number, supplier, PO number, purchase category (the campus one and yours) and account.
  - *Bar chart*: the line totals (tax and freight included) of every matching order line, by purchase order month,
    fiscal quarter or fiscal year. Empty steps are drawn as zero, and the chart stops at the newest order in the
    report, because nothing is known after it. The Transactions tab has the same chart of its matching lines, with
    money out and money in as separate bars by ledger date.
  - *Every order line* lists date, supplier, item, catalog number (only if some line has one), quantity, unit,
    unit price, sales tax, line total, PO number and status.
  - *By item* is the price-history table computed for the chosen period: items are grouped by catalog number, else
    by description (case and spacing ignored), always with the supplier; freight lines, repeat distributions of a
    line and lines with no unit price are skipped; first and latest price are the earliest and latest order in the
    period; a change over +100% or under -50% is flagged "check unit or pack size". Over all time it equals the
    price-history table. Opening a row lists each order of the item.
  - *By category* uses the rules in `purchase_categories` (reference/config.md), else the campus purchase category.
    Freight lines are always "Freight and shipping"; the first matching rule wins; the rest is "Uncategorized". Amounts
    are the same as in the strip above, so the categories add up to its total. The bars are then split by the seven
    largest categories and "All other categories".
  - *Check these* is worked out at build time over every fund and date, and gives reasons to look, not errors:
    (1) a description with software, license, subscription, "contract term" or a service, maintenance, support or
    coverage contract, agreement or plan, charged to an account in the Lab Supplies & Chemicals group; (2) the same
    supplier, item, quantity and unit price on another purchase order at most 30 days earlier (lines of $50 or more,
    freight left out), which can be a normal reorder; (3) purchase orders with status OPEN more than 180 days before the
    newest order in the report, once per purchase order. Ticks for "reviewed" are kept in the browser, with the notes.
  - *By supplier* gives order lines, distinct purchase orders, goods, sales tax, freight, total and last order date.
  - *Staff edition.* The same view; order lines charged to a personnel account are left out (as they are from the
    suppliers-by-account table) and the page says how many.
- **Notes and renames** live in the browser's localStorage under a key for the core and edition, keyed by a content
  hash of each line (date or fiscal year, fund, account, journal, description, supplier, amount, plus an occurrence
  count for identical lines), so they survive rebuilds from the same export. They are not in the file.

## Per-dollar split

For each complete fiscal year, every dollar of gross revenue is split into personnel,
supplies & services, other operating, campus assessment, and what is left (surplus) or
the shortfall (deficit). Buckets are set in `per_dollar_buckets`.

## Sankey

Revenue groups flow into the core; the core flows out to expense groups, the assessment,
bad-debt write-offs, recharges and deductions, and the surplus (or a "draw on reserves"
inflow when there is a deficit). Outflows under 2% are folded into "Smaller items" in the
shareable version. Inflow always equals outflow.

## Balance, bridge, forecast

- Balance series: cumulative operating net, month by month, from the start of the ledger.
- Bridge (latest complete fiscal year): beginning balance → + gross revenue → − each
  expense bucket → − assessment → = ending balance. The beginning balance comes from
  the Department P&L (sign flipped from the UC convention) or is $0 without it.
- Forecast (current fiscal year, needs at least 3 months posted): year-to-date net plus
  the remaining months as they went in each earlier complete year. Shown as a central
  projection with a low–high range; always called a projection.

## Purchases and price history (PO spend report)

- Canceled purchase orders (`PO Status` CANCELED) are left out of the purchases and price tables.
  The older supplier tables ("companies paid", concentration, PO vs GL) still count every line.
- An order line's total is its distribution amount, or its line amount when there is no distribution
  amount. The line amount includes the line's sales tax. Tax is counted once per order line, even when
  a line is split over several distributions.
- A line is freight when its item description or purchase category matches freight, shipping or
  handling (any case). Per fiscal year (by PO creation date): **freight** = freight lines without their tax;
  **goods** = every other line without its tax; **sales tax** = the tax on all lines; **total** = the sum of
  line totals = goods + sales tax + freight. Tax as % of goods = sales tax ÷ goods.
- Price history groups lines by catalog number (`Supplier Item Number`) when it is filled in, else by the item
  description with case and spacing ignored, always together with the supplier. Freight lines and lines with
  no unit price are skipped, and a split line counts once. Per group, in order of PO creation date: times
  ordered, total quantity, first and latest unit price, percent change = latest ÷ first − 1, lowest, highest,
  last order date.
- A change of more than +100% or less than −50% is flagged "check unit or pack size" and kept. A different pack
  size or unit of measure produces the same jump as a price change, and the export doesn't say which it was.

## Payroll by pay cycle (GL Transaction Listing)

- Payroll lines are expense lines on a personnel account (`personnel_prefixes`, default `50`). Wages, benefits and
  other personnel follow the expense groups ("Salaries & Wages", "Benefits", anything else).
- A line belongs to a pay cycle when its journal source contains UCPath and its journal name has a six-digit pay
  date followed by a cycle code, `_YYMMDDB2X_` or `_YYMMDDM0X_`: B = biweekly (hourly staff), M = monthly
  (salaried staff). Every other payroll-account line (adjustments, manual journals, names without a code) is
  "Other payroll journals and adjustments".
- Amounts are net: credits such as vacation usage reduce the totals. The three cycles add up to the
  fiscal year's personnel expense.
- This is a pay group, not a person. The ledger carries no employee names, so it cannot give cost per person;
  that needs a UCPath labor report. The table is kept out of the staff edition, like the personnel accounts.

## Card vendors (GLIDE)

- Only lines whose Journal Source contains Concur are used: their merchant column (`udfString4`) is the vendor.
  Other sources use that column for other things. A Concur line with no merchant is listed as "(no merchant listed)".
- Vendor names are tidied: a leading reference number of 8 or more digits, and prefixes such as `SQ *`, `TST*` and
  `PAYPAL *`, are removed; spaces are collapsed; names the export has in all capitals become Title Case.
- Per fiscal year and vendor: charges = number of debit lines, total = debits minus credits, last = latest date.
- The cardholder column is never read.

## PPMS usership

- Revenue = `Price` of order lines that are accepted or completed. Lines never accepted or
  completed are unconverted quotes, counted separately.
- Fiscal year from `Date Ordered`.
- Groups are case-folded before counting.
- Customer mix: share of revenue by affiliation (from confirmed `affiliations.csv`).
- Concentration: share of revenue from the top 5, 10 and 20 groups.
- Where two PPMS exports cover the same order dates, only the newer one is used for those
  dates, so an order removed from PPMS, or a line edited there, since the older export
  doesn't come back. A newer export missing more than a tenth of the older one's orders in
  those dates is treated as filtered and replaces nothing. `reports-needed.md` says which
  applies.
- New vs returning: a group is new in the first fiscal year it appears in the export
  (so the first year of the export is all "new" and is not shown).
- Turnaround: days from accepted to completed, per order. If 80% or more of orders go
  from accepted to completed within an hour, the dates were entered at billing and
  turnaround and backlog are reported as not measurable.
- Backlog: orders accepted but not completed at each month end.
- Heatmap: orders placed per month; months outside the export's dates are blank.
- Unbilled: completed lines with `Invoiced = N`.

## Affiliation guesses

From `Fin Account`. UC Davis chartstrings are UC Davis. For `EXTERNAL - …` accounts the
email domain decides: ucdavis.edu is UC Davis, another UC campus or lab domain is other
UC, `.edu`/`.org`/`.gov` and foreign academic domains are non-profit (medium confidence),
`.com`/`.bio`/`.io` are industry, and no domain is "not yet classified". Each guess
has a confidence and a reason. The core confirms them in `affiliations.csv`; confirmed rows
are never overwritten.

## RCCI tables

- Table 1: one row per PI group in the RCCI date window: affiliation, college/school,
  department, PI, spend, number of orders. Sorted UC Davis, other UC, external
  non-profit, industry, unclassified.
- Table 2: spend by college/school (UC Davis) or affiliation, with the share of the total.

## Submissions check (CoreOmics, optional)

Runs only when a CoreOmics submissions export is in the folder. The two systems share no ID.

- **Lab match.** A submission's PI is tied to a PPMS group by name: `high` = surname and first name;
  `medium` = a first initial, first and last name swapped, or two labs of one PI told apart by the
  institute; `low` = surname only, a similar spelling, or no lab under the PI's name but one under the
  submitter's. Each guess and its reason is in `lab_matches.csv`; rows marked `confirmed = Y` are kept.
  High and medium matches are used at once. A low match is only shown ("Lab match to confirm"): no
  order is tied to it until the row is confirmed.
- **Order match.** Each submission gets its lab's nearest order placed from 30 days before to 90 days
  after it. An order goes to one submission; a submission left with only taken orders "shares an order".
- **Per sample.** For each fiscal year complete in both the ledger and CoreOmics:
  revenue per sample = PPMS revenue from services not listed in `submissions: other_services` ÷ samples
  submitted; cost per sample = ledger expenses × cost share ÷ samples submitted. The cost share is
  `submissions: cost_share`, or, when that is null, the listed-out revenue's complement: submitted-sample
  revenue ÷ all PPMS revenue that year. Revenue is by order date and samples by submission date.
