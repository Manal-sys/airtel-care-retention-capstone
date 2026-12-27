import os
import json
import hashlib
import random
import re
from pathlib import Path

import pandas as pd

from mock_api import MockTicketAPI
from part_a_ingest import fetch_all


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUTPUTS = ROOT / "outputs"
CLEAN = DATA / "clean"

OUTPUTS.mkdir(exist_ok=True)
CLEAN.mkdir(parents=True, exist_ok=True)

MISSING = {"", "NA", "null", "None"}

SUBSCRIBER_COLUMNS = [
    "subscriber_id", "name", "phone", "city", "plan_id", "contract",
    "tenure_months", "monthly_charges_inr", "support_calls_30d",
    "autopay", "signup_date", "cancellation_reason",
    "retention_offer_declined", "churned",
    "tenure_months_imputed", "monthly_charges_inr_imputed",
    "support_calls_30d_imputed", "billing_mismatch",
    "signup_date_invalid"
]


def is_missing(value):
    return str(value).strip() in MISSING


def read_raw():
    return pd.read_csv(
        DATA / "raw_subscribers.csv",
        dtype=str,
        keep_default_na=False
    )


def audit_subscribers(raw, plans):
    df = raw.copy()
    missing = df.apply(lambda col: col.map(is_missing))

    exact_duplicates = int(df.duplicated().sum())
    after_exact = df.drop_duplicates()
    key_duplicates = int(after_exact["subscriber_id"].duplicated().sum())

    tenure = pd.to_numeric(df["tenure_months"], errors="coerce")
    charges = pd.to_numeric(df["monthly_charges_inr"], errors="coerce")
    total = pd.to_numeric(df["total_billed_inr"], errors="coerce")

    valid_billing = (
        tenure.between(1, 72)
        & charges.gt(0)
        & total.notna()
    )

    date_values = pd.to_datetime(df["signup_date"], errors="coerce")

    checks = [
        ("rows", len(df)),
        ("exact_duplicate_rows", exact_duplicates),
        ("key_duplicate_rows_after_exact", key_duplicates),
        ("missing_tenure_months", int(missing["tenure_months"].sum())),
        ("missing_monthly_charges_inr", int(missing["monthly_charges_inr"].sum())),
        ("missing_support_calls_30d", int(missing["support_calls_30d"].sum())),
        ("missing_plan_id", int(missing["plan_id"].sum())),
        ("contract_distinct_raw", df["contract"].nunique()),
        ("city_distinct_raw", df["city"].nunique()),
        ("tenure_out_of_range", int((tenure.notna() & ~tenure.between(1, 72)).sum())),
        ("monthly_charges_not_positive", int((charges.notna() & charges.le(0)).sum())),
        ("billing_total_mismatch", int((valid_billing & (total != tenure * charges)).sum())),
        ("unparseable_signup_date", int(date_values.isna().sum())),
        ("unknown_plan_id", int((~missing["plan_id"] & ~df["plan_id"].isin(plans)).sum())),
    ]

    pd.DataFrame(checks, columns=["check", "value"]).to_csv(
        OUTPUTS / "audit_report.csv", index=False
    )


def clean_subscribers(raw, valid_plans):
    df = raw.copy()

    # Trim every column and collapse repeated inner spaces.
    for col in df.columns:
        df[col] = (
            df[col].astype(str)
            .str.strip()
            .str.replace(r"\s+", " ", regex=True)
        )

    # Convert placeholders to missing, except cancellation_reason.
    for col in df.columns:
        if col != "cancellation_reason":
            df[col] = df[col].replace(list(MISSING), pd.NA)

    # Normalise text fields.
    df["name"] = df["name"].str.title()
    df["phone"] = df["phone"].str.replace(r"\D", "", regex=True).str[-10:]
    df["contract"] = (
        df["contract"].str.lower()
        .str.replace(" ", "-", regex=False)
        .replace({"mnth-to-month": "month-to-month"})
    )
    df["city"] = df["city"].str.title()

    # Remove exact duplicates, then keep the latest row for each subscriber.
    exact_dropped = int(df.duplicated().sum())
    df = df.drop_duplicates(keep="first").copy()

    df["_file_order"] = range(len(df))
    df["_last_updated_sort"] = pd.to_datetime(
        df["last_updated"], errors="coerce"
    )
    before = len(df)
    df = df.sort_values(
        ["_last_updated_sort", "_file_order"],
        kind="stable"
    ).drop_duplicates("subscriber_id", keep="last")
    stale_dropped = before - len(df)

    # Reject rows with missing or unknown plans.
    missing_plan = df["plan_id"].isna()
    unknown_plan = df["plan_id"].notna() & ~df["plan_id"].isin(valid_plans)

    rejected = []
    for _, row in df[missing_plan].iterrows():
        rejected.append({
            "entity": "subscriber",
            "record_id": row["subscriber_id"],
            "reason": "missing_plan_id"
        })
    for _, row in df[unknown_plan].iterrows():
        rejected.append({
            "entity": "subscriber",
            "record_id": row["subscriber_id"],
            "reason": "unknown_plan_id"
        })

    df = df[~(missing_plan | unknown_plan)].copy()

    # Convert numeric fields and flag values that need imputation.
    numeric_cols = [
        "tenure_months", "monthly_charges_inr", "support_calls_30d",
        "total_billed_inr", "retention_offer_declined", "churned"
    ]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["tenure_months"] = df["tenure_months"].where(
        df["tenure_months"].between(1, 72)
    )
    df["monthly_charges_inr"] = df["monthly_charges_inr"].where(
        df["monthly_charges_inr"] > 0
    )

    df["tenure_months_imputed"] = df["tenure_months"].isna()
    df["monthly_charges_inr_imputed"] = df["monthly_charges_inr"].isna()
    df["support_calls_30d_imputed"] = df["support_calls_30d"].isna()

    df["tenure_months"] = df["tenure_months"].fillna(
        df["tenure_months"].median()
    )
    df["support_calls_30d"] = df["support_calls_30d"].fillna(
        df["support_calls_30d"].median()
    )

    plan_medians = df.groupby("plan_id")["monthly_charges_inr"].transform("median")
    df["monthly_charges_inr"] = df["monthly_charges_inr"].fillna(plan_medians)

    # Parse dates.
    dates = pd.to_datetime(df["signup_date"], errors="coerce")
    df["signup_date_invalid"] = dates.isna()
    df["signup_date"] = dates.dt.strftime("%Y-%m-%d").fillna("")

    # Billing mismatch is evaluated only where neither input was imputed.
    eligible = (
        ~df["tenure_months_imputed"]
        & ~df["monthly_charges_inr_imputed"]
    )
    df["billing_mismatch"] = False
    df.loc[eligible, "billing_mismatch"] = (
        df.loc[eligible, "total_billed_inr"]
        != df.loc[eligible, "tenure_months"]
        * df.loc[eligible, "monthly_charges_inr"]
    )

    # Empty cancellation reason is legitimate.
    df["cancellation_reason"] = df["cancellation_reason"].fillna("")

    df = df.sort_values("subscriber_id").reset_index(drop=True)

    # Required integer columns.
    for col in ["tenure_months", "support_calls_30d",
                "retention_offer_declined", "churned"]:
        df[col] = df[col].fillna(0).astype(int)

    df = df[SUBSCRIBER_COLUMNS]
    return df, rejected, exact_dropped, stale_dropped


def fetch_tickets():
    api = MockTicketAPI()
    token = os.environ.get("CARE_API_TOKEN", "demo-key")
    headers = {"Authorization": f"Bearer {token}"}
    rows, _ = fetch_all(api, per_page=50, sleep=lambda seconds: None)
    return rows


def clean_other_sources(subscribers, rejected):
    subscriber_ids = set(subscribers["subscriber_id"].astype(str))

    # Tickets are fetched from the mock API.
    tickets = pd.DataFrame(fetch_tickets())
    if tickets.empty:
        tickets = pd.DataFrame(columns=[
            "ticket_id", "subscriber_id", "created_at", "category",
            "channel", "priority", "city", "agent_id",
            "resolution_hours", "text"
        ])

    orphan_tickets = tickets[~tickets["subscriber_id"].astype(str).isin(subscriber_ids)]
    for _, row in orphan_tickets.iterrows():
        rejected.append({
            "entity": "ticket",
            "record_id": row["ticket_id"],
            "reason": "orphan_subscriber"
        })

    tickets = tickets[tickets["subscriber_id"].astype(str).isin(subscriber_ids)].copy()
    if "created_at" in tickets:
        parsed = pd.to_datetime(tickets["created_at"], errors="coerce")
        tickets["created_at"] = parsed.dt.strftime("%Y-%m-%d %H:%M:%S").fillna("")
    if "resolution_hours" in tickets:
        tickets["resolution_hours"] = tickets["resolution_hours"].where(
            tickets["resolution_hours"].notna(), ""
        )
    tickets = tickets.sort_values("ticket_id").reset_index(drop=True)
    tickets.to_csv(CLEAN / "tickets.csv", index=False)

    # Monthly usage rows for subscribers not in the clean table are rejected.
    usage = pd.read_csv(DATA / "monthly_usage.csv", dtype=str, keep_default_na=False)
    orphan_usage = usage[~usage["subscriber_id"].astype(str).isin(subscriber_ids)]

    for _, row in orphan_usage.iterrows():
        rejected.append({
            "entity": "monthly_usage",
            "record_id": f"{row['subscriber_id']}|{row['month']}",
            "reason": "orphan_subscriber"
        })

    usage = usage[usage["subscriber_id"].astype(str).isin(subscriber_ids)].copy()
    usage = usage.sort_values(["subscriber_id", "month"]).reset_index(drop=True)
    usage.to_csv(CLEAN / "monthly_usage.csv", index=False)

    return len(tickets), len(usage), len(orphan_tickets), len(orphan_usage)


def imputation_experiment(raw, cleaned):
    original = raw.copy()
    original["monthly_charges_inr"] = pd.to_numeric(
        original["monthly_charges_inr"], errors="coerce"
    )
    original = original[
        original["monthly_charges_inr"].notna()
        & (original["monthly_charges_inr"] > 0)
    ].copy()

    # Keep only subscribers that survived cleaning.
    original = original[
        original["subscriber_id"].isin(cleaned["subscriber_id"])
    ].sort_values("subscriber_id")

    if len(original) < 200:
        raise ValueError("Not enough valid charges for the 200-row experiment.")

    rng = random.Random(7)
    hidden_indices = rng.sample(range(len(original)), 200)

    hidden = original.iloc[hidden_indices].copy()
    remaining = original.drop(original.index[hidden_indices]).copy()

    global_mean = remaining["monthly_charges_inr"].mean()
    global_median = remaining["monthly_charges_inr"].median()
    plan_medians = remaining.groupby("plan_id")["monthly_charges_inr"].median()

    mean_predictions = [global_mean] * len(hidden)
    median_predictions = [global_median] * len(hidden)
    plan_predictions = [
        plan_medians.get(plan, global_median) for plan in hidden["plan_id"]
    ]

    actual = hidden["monthly_charges_inr"].tolist()

    results = [
        ("global_mean", sum(abs(a - p) for a, p in zip(actual, mean_predictions)) / 200),
        ("global_median", sum(abs(a - p) for a, p in zip(actual, median_predictions)) / 200),
        ("plan_median", sum(abs(a - p) for a, p in zip(actual, plan_predictions)) / 200),
    ]

    pd.DataFrame(results, columns=["strategy", "mae_inr"]).to_csv(
        OUTPUTS / "imputation_experiment.csv", index=False
    )


def main():
    raw = read_raw()
    plans = pd.read_csv(DATA / "plans.csv", dtype=str, keep_default_na=False)
    valid_plans = set(plans["plan_id"].astype(str))

    audit_subscribers(raw, valid_plans)

    subscribers, rejected, exact_dropped, stale_dropped = clean_subscribers(
        raw, valid_plans
    )
    subscribers.to_csv(CLEAN / "subscribers.csv", index=False)

    tickets_out, usage_out, rejected_tickets, rejected_usage = clean_other_sources(
        subscribers, rejected
    )

    pd.DataFrame(
        rejected, columns=["entity", "record_id", "reason"]
    ).to_csv(OUTPUTS / "rejected_rows.csv", index=False)

    imputation_experiment(raw, subscribers)

    # Hash the subscriber output, then repeat the clean operation.
    first_hash = hashlib.sha256((CLEAN / "subscribers.csv").read_bytes()).hexdigest()

    subscribers_again, _, _, _ = clean_subscribers(raw, valid_plans)
    subscribers_again.to_csv(CLEAN / "subscribers.csv", index=False)
    second_hash = hashlib.sha256((CLEAN / "subscribers.csv").read_bytes()).hexdigest()

    clean_log = {
        "exact_duplicates_dropped": exact_dropped,
        "stale_key_duplicates_dropped": stale_dropped,
        "rejected_subscribers": len(rejected) - rejected_tickets - rejected_usage,
        "imputed_tenure_months": int(subscribers["tenure_months_imputed"].sum()),
        "imputed_monthly_charges_inr": int(subscribers["monthly_charges_inr_imputed"].sum()),
        "imputed_support_calls_30d": int(subscribers["support_calls_30d_imputed"].sum()),
        "billing_mismatch_flagged": int(subscribers["billing_mismatch"].sum()),
        "signup_date_invalid_flagged": int(subscribers["signup_date_invalid"].sum()),
        "subscribers_out": len(subscribers),
        "tickets_out": tickets_out,
        "usage_rows_out": usage_out,
        "rejected_tickets": rejected_tickets,
        "rejected_usage_rows": rejected_usage,
        "sha256_run1": first_hash,
        "sha256_run2": second_hash,
    }

    with open(OUTPUTS / "clean_log.json", "w", encoding="utf-8") as f:
        json.dump(clean_log, f, indent=2)

    print("Cleaning complete.")
    print("Subscribers:", len(subscribers))
    print("Tickets:", tickets_out)
    print("Monthly usage rows:", usage_out)
    print("Hashes match:", first_hash == second_hash)


if __name__ == "__main__":
    main()
