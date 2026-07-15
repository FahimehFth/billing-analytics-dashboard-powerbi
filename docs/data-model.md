# Data Model — Billing Analytics Dashboard

The report uses a **star schema**: one central fact table surrounded by
descriptive dimension tables. This keeps DAX simple, filters predictable, and
the model fast.

## Diagram (logical)

```
            ┌──────────────────┐              ┌──────────────────┐
            │    Customers     │              │     Calendar     │
            │  (dimension)     │              │  (dimension)     │
            ├──────────────────┤              ├──────────────────┤
            │ customer_id (PK) │              │ Date (PK)        │
            │ customer_name    │              │ Year, Quarter    │
            │ segment          │              │ Month, MonthName │
            │ region           │              │ MonthNo, YearMonth│
            │ signup_date      │              │ …                │
            └────────┬─────────┘              └────────┬─────────┘
                     │ 1                               │ 1
                     │                                 │
                     │ *                               │ *
            ┌────────┴─────────────────────────────────┴────────┐
            │                     Invoices                       │
            │                    (fact table)                    │
            ├────────────────────────────────────────────────────┤
            │ invoice_id (PK)                                    │
            │ customer_id (FK → Customers)                       │
            │ invoice_date (FK → Calendar[Date])                 │
            │ due_date                                           │
            │ paid_date (nullable)                               │
            │ amount        ← measure input                     │
            │ status        (Paid / Overdue / Pending)          │
            │ Days Overdue  (calculated in Power Query)          │
            └────────────────────────────────────────────────────┘
```

## Fact table

**Invoices** — grain: **one row per invoice**. This is the only table that
holds numeric, additive facts (`amount`, `Days Overdue`). All measures in
`dax/measures.dax` aggregate over this table.

## Dimension tables

| Table | Role | Key | Attributes used for slicing / grouping |
|-------|------|-----|----------------------------------------|
| **Customers** | Who was billed | `customer_id` | `segment`, `region`, `customer_name`, `signup_date` |
| **Calendar** | When | `Date` | `Year`, `Quarter`, `Month`, `MonthName`, `YearMonth` |

## Relationships

| From (many) | To (one) | Cardinality | Cross-filter | Active |
|-------------|----------|-------------|--------------|--------|
| `Invoices[customer_id]` | `Customers[customer_id]` | \* : 1 | Single | Yes |
| `Invoices[invoice_date]` | `Calendar[Date]` | \* : 1 | Single | Yes |

- Single-direction filtering (dimension → fact) is deliberate: dimensions
  filter the fact, not the other way around.
- `invoice_date` is the active date relationship (billing activity by date).
  If you later need to analyse by `due_date` or `paid_date`, add inactive
  relationships to `Calendar[Date]` and activate them per-measure with
  `USERELATIONSHIP`.

## Calendar table (must be created in Power BI)

The CSVs do **not** include a date dimension — create one in Power BI and
**mark it as a Date Table** (Table tools ▸ *Mark as date table* ▸ choose
`Date`). This is required for the time-intelligence measures
(`SAMEPERIODLASTYEAR`, DSO period math) to behave correctly.

Suggested DAX calculated table:

```DAX
Calendar =
VAR MinDate = MIN ( Invoices[invoice_date] )
VAR MaxDate = MAX ( Invoices[invoice_date] )
RETURN
ADDCOLUMNS (
    CALENDAR ( DATE ( YEAR ( MinDate ), 1, 1 ), DATE ( YEAR ( MaxDate ), 12, 31 ) ),
    "Year", YEAR ( [Date] ),
    "Quarter", "Q" & QUARTER ( [Date] ),
    "MonthNo", MONTH ( [Date] ),
    "MonthName", FORMAT ( [Date], "MMM" ),
    "YearMonth", FORMAT ( [Date], "YYYY-MM" )
)
```

After creating it: build the relationship to `Invoices[invoice_date]`, sort
`MonthName` by `MonthNo`, and mark the table as a date table on `[Date]`.
