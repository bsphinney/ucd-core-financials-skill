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
| 5 | expense | as posted |
| 3 (300001) | carry-forward | excluded from every operating figure; listed for reference |

Special accounts override the digit rule:
- **Assessment**: 770009 and 775004 (Central Campus Income Assessment), shown as a cost.
- **Bad-debt write-offs**: 445100, reported on their own line and never added to the
  assessment.
- **Recharges paid out from revenue accounts** (an income-class account with a net
  debit, e.g. 770006): shown as a deduction, not as negative revenue.

## Core totals

- Gross revenue = sum of the revenue groups, before the assessment.
- Operating income = gross revenue − assessment − write-offs − deductions.
- Operating expense = class-5 accounts.
- Operating net = operating income − operating expense.
- Earned revenue = internal recharge (775000) + external sales (410000).
- Cost recovery = earned revenue ÷ operating expense, by fiscal year.

Every build checks these identities (see `checks.md`): income − expense = net; gross −
assessment − write-offs − deductions = income; Sankey inflow = outflow; expense groups
sum to expense; each group equals its accounts; PPMS revenue by year = total.

## Campus income assessment

- Total = accounts 770009 + 775004.
- Shown three ways: dollars per fiscal year (internal), cents per dollar of gross revenue
  (shareable), and share of external sales.
- **15% check.** For each month, the assessment *for* that month is compared with 15% of
  that month's external sales (410000), to the cent. The month comes from the journal
  name ("Campus Income Assessment - February 2024"), because campus posts each charge at
  the end of the following month; without a named month, the posting month is used.
  Months after the most recent charge are listed as "not yet charged", not as mismatches.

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
