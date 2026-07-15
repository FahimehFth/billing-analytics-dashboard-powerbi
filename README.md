# Billing Analytics Dashboard

A Power BI dashboard that turns raw, messy billing data into a clean star-schema
model and tracks receivables health — how much is billed, how much is overdue,
and how long cash takes to collect.

🔗 **Live workbook:** `Billing-Analytics.pbix` (open in Power BI Desktop)

## Business Question

**"How healthy are our receivables, and where is overdue revenue concentrated?"**

Finance and billing teams need to know, at a glance: how much has been billed
over time, what share is overdue, how long invoices take to get paid (DSO),
whether billing is growing or shrinking year over year, and which customers
carry the most overdue balance so collections effort can be prioritized.

## Approach

**1. Data model (star schema).** A single `Invoices` fact table (one row per
invoice) relates to two dimensions — `Customers` (segment, region) and a
`Calendar` date table marked as a date table for time-intelligence. Single-
direction relationships keep filtering predictable. See
[docs/data-model.md](docs/data-model.md).

**2. Power Query (M).** The raw CSVs ship with deliberate real-world data
quality problems. The transformations in
[power-query/transformations.pq](power-query/transformations.pq):
- parse **four mixed date formats** into proper dates via a reusable
  `fnParseDate` function,
- **remove ~30 duplicate invoice rows**,
- **standardize `customer_name` casing** (trim + proper case),
- fill **~15 missing region values**,
- add a calculated **`Days Overdue`** column,
- merge invoices with customers to validate the key.

**3. DAX measures.** Core receivables metrics in
[dax/measures.dax](dax/measures.dax): `Total Billed`, `Total Overdue`,
`Total Paid`, `% Overdue`, `DSO` (Days Sales Outstanding), `YoY Billing
Growth %`, `MoM Billing Growth %`, and a rank-based `Is Top 10 Overdue
Customer` measure used to filter the customer risk table.

## Key Findings

- **Billed revenue declined ~17.5% year-over-year** (2023 → 2024), a clear
  downward trend rather than a one-off dip, the month-by-month view shows it
  wasn't a single bad quarter but a gradual pull-back across the year.
- **Overdue risk is heavily concentrated in the Enterprise segment.** All of
  the top 10 highest-overdue accounts are Enterprise customers, and Enterprise
  carries roughly **3x the overdue exposure** of Mid-Market and dramatically
  more than SMB.
- Read together, the revenue decline and the Enterprise-concentrated overdue
  risk point to the same place: a small group of large accounts that may be
  worth a dedicated collections and retention review.

## Dashboard Overview

Three report pages, built in Power BI Desktop:

**Page 1 — Overview** (`Overview.png`)
KPI cards for Total Billed, % Overdue, and DSO, plus a monthly Total Billed
trend line (Jan 2023 – Dec 2024).

**Page 2 — Customer Risk** (`Customer Risk.png`)
A ranked table of the top 10 customers by overdue amount (customer, segment,
total overdue, DSO, rank), alongside a bar chart of total overdue by segment.
Answers "where is the risk concentrated?"

**Page 3 — Trends** (`Trends.png`)
A Billed vs. Paid line chart over time, a month-over-month billing growth
chart, and a YoY Billing Growth % card. Answers "is the business growing or
shrinking, and how fast?"

## Tools Used

- **Power BI Desktop** — data model, DAX, report visuals
- **Power Query (M)** — data cleaning and transformation
- **Python** (`pandas`, `faker`) — synthetic data generation
- **Star schema** dimensional modelling

## Files

```
billing-analytics-dashboard/
├── README.md                       ← this file
├── Billing-Analytics.pbix          ← full Power BI report (data, model, DAX, visuals)
├── Overview.png                    ← Page 1 screenshot
├── Customer Risk.png               ← Page 2 screenshot
├── Trends.png                      ← Page 3 screenshot
├── data/
│   ├── generate_data.py            ← Python script that builds the CSVs
│   ├── customers.csv               ← ~150 customers (dimension source)
│   └── invoices.csv                ← ~1,230 rows / 1,200 unique invoices (fact source)
├── power-query/
│   └── transformations.pq          ← M code: clean, dedupe, type, Days Overdue
├── dax/
│   └── measures.dax                ← all report measures
└── docs/
    └── data-model.md               ← star schema, relationships, Calendar setup
```

## Reproducing the report

1. Open **Power BI Desktop** → *Get Data* → *Text/CSV* → import
   `data/customers.csv` and `data/invoices.csv`.
2. In *Transform Data*, apply the queries from
   `power-query/transformations.pq` (update the file paths inside them).
3. Create the **Calendar** table (DAX snippet in `docs/data-model.md`) and
   mark it as a date table.
4. Build the relationships: `Invoices[customer_id] → Customers[customer_id]`
   and `Invoices[invoice_date] → Calendar[Date]`.
5. Add the measures from `dax/measures.dax`.
6. Build the three report pages as described above.

Or simply open `Billing-Analytics.pbix` directly, everything is already built.

---
_Data is fully synthetic (generated with Faker) and contains no real customer
information._