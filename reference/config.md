# core-config.yaml

`python run.py init <folder>` writes this file; edit it by hand afterwards.

| Field | Meaning | Example |
|---|---|---|
| `core_name` | Full name, used in titles and footers | `Example Core` |
| `short_name` | Short name for the centre of the Sankey | `Example Core` |
| `financial_department` | Aggie Enterprise Financial Department code | `XEXC001` |
| `project` | Recharge project number (optional) | `AR09999901` |
| `funds` | Funds to analyse, each with a label and a role | see below |
| `personnel_prefixes` | Account prefixes treated as personnel; removed from the staff edition | `["50"]` |
| `paid_staff` | Paid staff headcount. With 2 or fewer, no staff edition is built, because its yearly personnel totals would reveal individual pay | `null` (unknown: edition built, with a warning) |
| `brand` | Dashboard colours | `{primary: "#022851", accent: "#FFBF00"}` |
| `rcci_window` | Date window (Date Ordered) for RCCI Tables 1 and 2 | `{start: "2024-07-01", end: "2025-06-30"}` |
| `fixed_costs` | Which expenses count as fixed: expense `groups`, plus single `accounts` by number or name. Sets the `fixed` column agents use for "percent fixed" | `null` (the personnel groups) |
| `submissions` | Only with a CoreOmics export, for cost and revenue per sample. `other_services`: PPMS services whose samples never come through CoreOmics (text found in the service name). `cost_share`: share of expenses belonging to submitted-sample work, 0 to 1; `null` = its share of PPMS revenue | `{other_services: [], cost_share: null}` |
| `purchase_categories` | Your own categories for the order lines in the PO spend report; see below | `[]` (the campus purchase categories) |
| `campus_charge_providers` | Names for internal charges shown as "Not identified"; same `{name, match}` rules, searched in the journal text | `[]` |
| `campus_charge_types` | Your own types for internal charges, checked before the built-in ones; same rules | `[]` |
| `assessment_note` | Your own sentence for the assessment panel; `null` keeps the neutral default | `null` |
| `coa_overrides` | Override any key of `reference/ucd-chart-of-accounts.yaml` | `{}` |

## Funds

```yaml
funds:
  "12100": {label: "Sales and Services Rate Based", role: operating}
  "16200": {label: "Sales and Service Reserves", role: reserve}
  "13U00": {label: "University Common Funds", role: general}
```

Roles: `operating`, `reserve`, `general`, `workshop`, `other`. They are labels for
readers; every listed fund is included in the totals. Quote fund codes so `13U00` and
`12100` stay text. Leave out grant funds (20xxx) unless you want them in the core's
operating picture.

## Your own purchase categories

Campus puts very different things in one purchase category. Give the core its own with a name and a search for each:

```yaml
purchase_categories:
  - {name: "Service contracts", match: 'coverage OR "service contract"'}
  - {name: "Columns", match: "column NOT holder"}
  - {name: "Enzymes", match: "trypsin OR pepsin"}
```

- `match` is written as in the dashboard's search box: words must all appear; `OR`, `NOT`, brackets and "exact phrases"
  work, in any case. It looks at the item, catalog number, supplier, PO number, campus category and account. Put a match
  that holds double quotes inside single quotes.
- Rules are tried from the top and the first match wins, so put the specific ones first.
- Freight lines are always "Freight and shipping". A line no rule matches is "Uncategorized", so nothing is lost.
- Words match inside longer words: `tips` also finds `epTIPS`, and `column` finds `columns`.
- Rebuild to see the change. Try a search on the Purchases tab first to see what a rule would catch.

## Overriding campus defaults

```yaml
coa_overrides:
  assessment_rate: 0.15
  expense_groups:
    - {name: "Salaries & Wages", prefixes: ["500", "501"], personnel: true}
    - {name: "Benefits", prefixes: ["508", "505", "506"], personnel: true}
    - {name: "Instrument Service Contracts", accounts: ["532302"]}
    - {name: "Other Operating", catch_all: true}
```

Groups are matched in order and the first match wins: exact `accounts` first, then
`prefixes`. Keep one `catch_all` group last. If you rename groups, update
`per_dollar_buckets` to match.

## publications

Used only by `run.py publications`.

| Key | Default | Meaning |
|---|---|---|
| `core_names` | `[core_name]` | Every name the core has gone by, and staff surnames people thank. A paper "names the core" if any appears in its record or full text. |
| `other_facilities` | `[]` | Facilities offering similar services. A paper naming one of them and not this core is listed under "Names another facility" instead of being flagged. Use the facility's full name, or a director's surname with "lab" or "laboratory" ("Hammock lab"): a bare surname also matches unrelated authors and acknowledgments. |
| `technique_terms` | none (required) | Words a methods section uses when your service was used. `*` is a wildcard: `"proteom*"`. |
| `technique_also` | `[]` | Optional second list: a paper must also mention one of these. Separates, for example, proteomics (`["trypsin", "tryptic", "peptide*", "proteomic*"]`) from metabolomics when both use "mass spectrometry". |
| `institution` | `"Davis"` | The matched author's affiliation must contain this, unless the PI and a submitter are both authors. |
| `years_after` | `3` | How long after a lab's last order a paper still counts. |
| `follow_up_years` | `3` | Labs with orders this recent and no paper since are listed to follow up. |
| `core_staff` | `[]` | Surnames of current and past staff. A paper that credits the core with none of them as an author (at `institution`, so a namesake elsewhere doesn't count) goes on the "Credited, no staff author" sheet. |
| `core_grants` | `[]` | Grant-funded instruments and the words of their acknowledgment, e.g. `{instrument: "Lumos", ack: ["S10OD000000"]}`. Used by `--methods-check`: a paper that credits the core and names one of these instruments but lacks its acknowledgment probably didn't use the methods text the core supplies. Grant numbers match whatever their spacing or hyphens. |
