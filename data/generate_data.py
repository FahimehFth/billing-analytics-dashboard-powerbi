"""
Synthetic data generator for the Billing Analytics Dashboard portfolio project.

Produces two CSV files:
  - customers.csv  (~150 customers)
  - invoices.csv   (~1,200 invoices, Jan 2023 - Dec 2024)

Data quality issues are deliberately injected so the Power Query cleaning
steps have something realistic to fix:
  - ~30 duplicate invoice rows
  - inconsistent date formats in ~10% of rows
  - inconsistent casing in customer_name
  - ~15 missing region values

Run:  python generate_data.py
"""

import random
from datetime import timedelta

import numpy as np
import pandas as pd
from faker import Faker

# Reproducible output so the CSVs are stable between runs.
SEED = 42
random.seed(SEED)
np.random.seed(SEED)
fake = Faker()
Faker.seed(SEED)

N_CUSTOMERS = 150
N_INVOICES = 1200
N_DUPLICATE_INVOICES = 30
N_MISSING_REGIONS = 15
INCONSISTENT_DATE_FRACTION = 0.10

SEGMENTS = ["SMB", "Mid-Market", "Enterprise"]
SEGMENT_WEIGHTS = [0.55, 0.30, 0.15]
REGIONS = ["North America", "EMEA", "APAC", "LATAM"]
REGION_WEIGHTS = [0.45, 0.30, 0.15, 0.10]

# Typical invoice size scales with customer segment.
SEGMENT_AMOUNT_RANGE = {
    "SMB": (200, 3000),
    "Mid-Market": (2000, 15000),
    "Enterprise": (10000, 80000),
}

PERIOD_START = pd.Timestamp("2023-01-01")
PERIOD_END = pd.Timestamp("2024-12-31")
# "Today" for the dataset — invoices after this can still be Pending/Overdue.
AS_OF_DATE = pd.Timestamp("2025-01-31")


def messy_case(name: str) -> str:
    """Randomly mangle casing so customer_name needs standardizing."""
    roll = random.random()
    if roll < 0.15:
        return name.upper()
    if roll < 0.30:
        return name.lower()
    if roll < 0.40:
        return f"  {name} "  # stray whitespace
    return name


def build_customers() -> pd.DataFrame:
    rows = []
    for i in range(1, N_CUSTOMERS + 1):
        customer_id = f"C{i:04d}"
        name = fake.company()
        segment = random.choices(SEGMENTS, weights=SEGMENT_WEIGHTS)[0]
        region = random.choices(REGIONS, weights=REGION_WEIGHTS)[0]
        signup_date = fake.date_between(start_date="-4y", end_date="-1y")
        rows.append(
            {
                "customer_id": customer_id,
                "customer_name": messy_case(name),
                "segment": segment,
                "region": region,
                "signup_date": signup_date.strftime("%Y-%m-%d"),
            }
        )
    df = pd.DataFrame(rows)

    # Inject ~15 missing region values.
    missing_idx = np.random.choice(df.index, size=N_MISSING_REGIONS, replace=False)
    df.loc[missing_idx, "region"] = np.nan
    return df


def format_date_messy(ts: pd.Timestamp, force_alt: bool) -> str:
    """Return an ISO date normally, but an alternate format for ~10% of rows."""
    if force_alt:
        # Unambiguous alternates only: a single US M/D/Y slash format plus two
        # text-month formats. We avoid mixing M/D and D/M slash formats, which
        # would be impossible to disambiguate deterministically on parse.
        fmt = random.choice(["%m/%d/%Y", "%d-%b-%Y", "%b %d, %Y"])
        return ts.strftime(fmt)
    return ts.strftime("%Y-%m-%d")


def build_invoices(customers: pd.DataFrame) -> pd.DataFrame:
    customer_ids = customers["customer_id"].tolist()
    segment_by_id = dict(zip(customers["customer_id"], customers["segment"]))

    rows = []
    for i in range(1, N_INVOICES + 1):
        invoice_id = f"INV{i:05d}"
        customer_id = random.choice(customer_ids)
        segment = segment_by_id[customer_id]

        invoice_date = fake.date_between_dates(
            date_start=PERIOD_START.date(), date_end=PERIOD_END.date()
        )
        invoice_ts = pd.Timestamp(invoice_date)
        terms_days = random.choice([15, 30, 30, 30, 45, 60])
        due_ts = invoice_ts + timedelta(days=terms_days)

        low, high = SEGMENT_AMOUNT_RANGE[segment]
        amount = round(random.uniform(low, high), 2)

        # Decide payment outcome.
        # If the invoice is very recent relative to AS_OF_DATE it may still be pending.
        days_since_due = (AS_OF_DATE - due_ts).days
        roll = random.random()

        paid_ts = None
        if days_since_due < 0:
            # Not yet due.
            status = "Pending"
        else:
            if roll < 0.70:
                # Paid — usually near the due date, sometimes late.
                offset = int(np.random.normal(loc=-2, scale=12))
                paid_ts = due_ts + timedelta(days=offset)
                if paid_ts < invoice_ts:
                    paid_ts = invoice_ts + timedelta(days=random.randint(1, terms_days))
                if paid_ts > AS_OF_DATE:
                    paid_ts = AS_OF_DATE
                status = "Paid"
            elif roll < 0.90:
                status = "Overdue"
            else:
                status = "Pending"

        force_alt = random.random() < INCONSISTENT_DATE_FRACTION
        rows.append(
            {
                "invoice_id": invoice_id,
                "customer_id": customer_id,
                "invoice_date": format_date_messy(invoice_ts, force_alt),
                "due_date": format_date_messy(due_ts, force_alt),
                "paid_date": (
                    format_date_messy(paid_ts, force_alt)
                    if paid_ts is not None
                    else ""
                ),
                "amount": amount,
                "status": status,
            }
        )

    df = pd.DataFrame(rows)

    # Inject ~30 duplicate invoice rows (full-row duplicates of existing invoices).
    dup_idx = np.random.choice(df.index, size=N_DUPLICATE_INVOICES, replace=False)
    duplicates = df.loc[dup_idx].copy()
    df = pd.concat([df, duplicates], ignore_index=True)

    # Shuffle so duplicates aren't all at the bottom.
    df = df.sample(frac=1, random_state=SEED).reset_index(drop=True)
    return df


def main() -> None:
    customers = build_customers()
    invoices = build_invoices(customers)

    customers.to_csv("customers.csv", index=False)
    invoices.to_csv("invoices.csv", index=False)

    print(f"customers.csv: {len(customers)} rows")
    print(f"  missing regions: {customers['region'].isna().sum()}")
    print(f"invoices.csv: {len(invoices)} rows "
          f"(incl. {N_DUPLICATE_INVOICES} injected duplicates)")
    print("  status counts:")
    print(invoices["status"].value_counts().to_string())


if __name__ == "__main__":
    main()
