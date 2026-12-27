import sqlite3
import time
import re
import numpy as np
import pandas as pd
import duckdb

DB = "data/care.db"
OUT = "outputs"

con = sqlite3.connect(DB)
con.execute("PRAGMA foreign_keys = ON")

# Read the SQL queries from queries.sql
with open("queries.sql", encoding="utf-8") as f:
    query_text = f.read()

def get_query(name):
    pattern = rf"-- name: {name}\s*\n(.*?);"
    match = re.search(pattern, query_text, flags=re.S)
    if not match:
        raise ValueError(f"Could not find {name}")
    return match.group(1).strip()

def timed_sql(name):
    query = get_query(name)
    start = time.perf_counter()
    result = pd.read_sql_query(query, con)
    seconds = time.perf_counter() - start
    return result, seconds

# Load source tables
sub = pd.read_sql_query("SELECT * FROM subscribers", con)
plans = pd.read_sql_query("SELECT * FROM plans", con)
tickets = pd.read_sql_query("SELECT * FROM tickets", con)
usage = pd.read_sql_query("SELECT * FROM monthly_usage", con)

# Pandas Q02: plan summary
def pandas_q02():
    merged = sub.merge(plans[["plan_id"]], on="plan_id", how="inner")
    result = merged.groupby("plan_id").agg(
        subscribers=("subscriber_id", "count"),
        avg_charges_inr=("monthly_charges_inr", "mean"),
        churn_rate_pct=("churned", "mean")
    ).reset_index()
    result["avg_charges_inr"] = result["avg_charges_inr"].round(2)
    result["churn_rate_pct"] = (result["churn_rate_pct"] * 100).round(2)
    return result[["plan_id", "subscribers", "avg_charges_inr", "churn_rate_pct"]]

# Pandas Q03: all plans, including unused plans
def pandas_q03():
    result = plans[["plan_id", "plan_name"]].merge(
        sub.groupby("plan_id").size().rename("subscribers"),
        on="plan_id", how="left"
    )
    result["subscribers"] = result["subscribers"].fillna(0).astype(int)
    return result.sort_values("plan_id").reset_index(drop=True)

# Pandas Q05: subscriber set operations
def pandas_q05():
    billing = set(tickets.loc[tickets.category == "billing", "subscriber_id"])
    router = set(tickets.loc[tickets.category == "router", "subscriber_id"])
    return pd.DataFrame([{
        "n_union_all": len(billing) + len(router),
        "n_union": len(billing | router),
        "n_intersect": len(billing & router),
        "n_billing_only": len(billing - router)
    }])

# Pandas Q07: top three subscribers in each city
def pandas_q07():
    d = sub[["city", "subscriber_id", "monthly_charges_inr"]].copy()
    d["rnk"] = d.groupby("city")["monthly_charges_inr"].rank(
        method="min", ascending=False
    )
    d["dense_rnk"] = d.groupby("city")["monthly_charges_inr"].rank(
        method="dense", ascending=False
    )
    d = d.sort_values(
        ["city", "monthly_charges_inr", "subscriber_id"],
        ascending=[True, False, True]
    )
    d["row_num"] = d.groupby("city").cumcount() + 1
    d["city_avg_charges_inr"] = d.groupby("city")[
        "monthly_charges_inr"
    ].transform("mean").round(2)
    d = d[d["row_num"] <= 3]
    return d[[
        "city", "subscriber_id", "monthly_charges_inr",
        "row_num", "rnk", "dense_rnk", "city_avg_charges_inr"
    ]].reset_index(drop=True)

# Pandas Q08: monthly usage trend
def pandas_q08():
    d = usage.copy()
    d["month"] = d["month"].astype(str)
    d = d.sort_values(["subscriber_id", "month"]).copy()

    grouped = d.groupby("subscriber_id")["data_gb"]
    d["usage_sep_gb"] = grouped.shift(1)
    d["usage_3m_avg_gb"] = grouped.transform(
        lambda s: s.rolling(3, min_periods=1).mean()
    )

    d = d[d["month"] == "2026-10"].copy()
    d["usage_change_pct"] = (
        100 * (d["data_gb"] - d["usage_sep_gb"])
        / d["usage_sep_gb"].replace(0, np.nan)
    )

    d = d.rename(columns={"data_gb": "usage_oct_gb"})
    for col in [
        "usage_oct_gb", "usage_sep_gb",
        "usage_change_pct", "usage_3m_avg_gb"
    ]:
        d[col] = d[col].round(2)

    return d[[
        "subscriber_id", "usage_oct_gb", "usage_sep_gb",
        "usage_change_pct", "usage_3m_avg_gb"
    ]].reset_index(drop=True)

pandas_functions = {
    "q02_plan_summary": pandas_q02,
    "q03_plan_leftjoin": pandas_q03,
    "q05_set_operations": pandas_q05,
    "q07_top_per_city": pandas_q07,
    "q08_usage_trend": pandas_q08
}

# Compare SQL and pandas outputs
reconciliation = []

for name, pandas_function in pandas_functions.items():
    sql_result, _ = timed_sql(name)
    other_result = pandas_function()

    sql_result = sql_result.sort_values(
        list(sql_result.columns)
    ).reset_index(drop=True)
    other_result = other_result.sort_values(
        list(other_result.columns)
    ).reset_index(drop=True)

    match = sql_result.shape == other_result.shape

    if match:
        for col in sql_result.columns:
            if pd.api.types.is_numeric_dtype(sql_result[col]):
                a = pd.to_numeric(sql_result[col], errors="coerce").to_numpy()
                b = pd.to_numeric(other_result[col], errors="coerce").to_numpy()
                if not np.allclose(a, b, atol=0.01 + 1e-9, rtol=0, equal_nan=True):
                    match = False
                    break
            elif not sql_result[col].fillna("").astype(str).equals(
                other_result[col].fillna("").astype(str)
            ):
                match = False
                break

    reconciliation.append({
        "query": name,
        "engine": "pandas",
        "rows_sql": len(sql_result),
        "rows_other": len(other_result),
        "match": bool(match)
    })

# DuckDB Q07 reconciliation
duck = duckdb.connect()
duck.register("subscribers", sub)
duck_q07, duck_q07_seconds = None, None

start = time.perf_counter()
duck_q07 = duck.execute(get_query("q07_top_per_city")).df()
duck_q07_seconds = time.perf_counter() - start

sqlite_q07, sqlite_q07_seconds = timed_sql("q07_top_per_city")
duck_q07 = duck_q07.sort_values(
    list(duck_q07.columns)
).reset_index(drop=True)
sqlite_q07 = sqlite_q07.sort_values(
    list(sqlite_q07.columns)
).reset_index(drop=True)

duck_match = sqlite_q07.shape == duck_q07.shape
if duck_match:
    for col in sqlite_q07.columns:
        if pd.api.types.is_numeric_dtype(sqlite_q07[col]):
            if not np.allclose(
                sqlite_q07[col].to_numpy(),
                duck_q07[col].to_numpy(),
                atol=0.01 + 1e-9, rtol=0, equal_nan=True
            ):
                duck_match = False
                break
        elif not sqlite_q07[col].astype(str).equals(duck_q07[col].astype(str)):
            duck_match = False
            break

reconciliation.append({
    "query": "q07_top_per_city",
    "engine": "duckdb",
    "rows_sql": len(sqlite_q07),
    "rows_other": len(duck_q07),
    "match": bool(duck_match)
})

# Q01 without LIMIT and OFFSET
q01 = get_query("q01_filter")
q01_unpaged = re.sub(
    r"\s+LIMIT\s+\d+\s+OFFSET\s+\d+\s*$", "", q01,
    flags=re.I
)
unpaged_count = pd.read_sql_query(
    f"SELECT COUNT(*) AS n FROM ({q01_unpaged})",
    con
)["n"].iloc[0]

with open(f"{OUT}/q01_unpaged_rows.txt", "w") as f:
    f.write(str(int(unpaged_count)) + "\n")

# Engine timings for Q07 and Q08
timings = []

for name in ["q07_top_per_city", "q08_usage_trend"]:
    _, seconds = timed_sql(name)
    timings.append({"engine": "SQLite", "query": name, "seconds": seconds})

    start = time.perf_counter()
    pandas_functions[name]()
    timings.append({
        "engine": "pandas",
        "query": name,
        "seconds": time.perf_counter() - start
    })

    if name == "q07_top_per_city":
        duck.register("subscribers", sub)
    else:
        duck.register("monthly_usage", usage)

    start = time.perf_counter()
    duck.execute(get_query(name)).df()
    timings.append({
        "engine": "DuckDB",
        "query": name,
        "seconds": time.perf_counter() - start
    })

pd.DataFrame(reconciliation).to_csv(
    f"{OUT}/sql_pandas_reconciliation.csv", index=False
)
pd.DataFrame(timings).to_csv(
    f"{OUT}/engine_comparison.csv", index=False
)

print("Reconciliation results:")
print(pd.DataFrame(reconciliation).to_string(index=False))
print("\nQ01 unpaged rows:", int(unpaged_count))
print("\nEngine comparison:")
print(pd.DataFrame(timings).to_string(index=False))

duck.close()
con.close()
