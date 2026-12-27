import os
import sqlite3
import pandas as pd

os.makedirs("data", exist_ok=True)
os.makedirs("outputs", exist_ok=True)

DB_PATH = "data/care.db"

def connect():
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    return con

def load_table(con, table, path, columns, conversions=None):
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df = df[columns]

    if conversions:
        for col, func in conversions.items():
            df[col] = df[col].map(func)

    df.to_sql(table, con, if_exists="append", index=False)



def run_constraint_tests(con):
    results = []

    def attempt(name, sql, params):
        try:
            con.execute(sql, params)
            results.append({"test": name, "raised": False, "message": "No error"})
        except sqlite3.IntegrityError as e:
            results.append({"test": name, "raised": True, "message": str(e)})
        finally:
            con.rollback()

    cols = """subscriber_id, name, phone, city, plan_id, contract,
              tenure_months, monthly_charges_inr, support_calls_30d,
              autopay, retention_offer_declined, churned"""

    insert = f"INSERT INTO subscribers ({cols}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"

    attempt("fk_unknown_plan", insert,
        ("S9998","Test","9999999998","Delhi","P99","Monthly",12,500,0,1,0,0))

    attempt("pk_duplicate", insert,
        ("S0001","Test","9999999997","Delhi","P01","Monthly",12,500,0,1,0,0))

    phone = con.execute("SELECT phone FROM subscribers LIMIT 1").fetchone()[0]
    attempt("unique_phone", insert,
        ("S9997","Test",phone,"Delhi","P01","Monthly",12,500,0,1,0,0))

    attempt("not_null_name", insert,
        ("S9996",None,"9999999996","Delhi","P01","Monthly",12,500,0,1,0,0))

    attempt("fk_unknown_subscriber", """
        INSERT INTO tickets
        (ticket_id, subscriber_id, created_at, category, channel,
         priority, city, agent_id, resolution_hours, text)
        VALUES (?,?,?,?,?,?,?,?,?,?)
    """, ("T99999","S9999","2026-01-01","billing","Email",
          "Low","Delhi","A01",None,"Test"))

    try:
        con.execute("""
            INSERT INTO subscribers
            (subscriber_id,name,phone,city,plan_id,contract,tenure_months,
             monthly_charges_inr,autopay,retention_offer_declined,churned)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, ("S9995","Default Test","9999999995","Delhi","P01",
              "Monthly",12,500,1,0,0))

        row = con.execute("""
            SELECT country,support_calls_30d FROM subscribers
            WHERE subscriber_id='S9995'
        """).fetchone()

        results.append({
            "test":"defaults",
            "raised":False,
            "message":f"country={row[0]};support_calls_30d={row[1]}"
        })
    finally:
        con.rollback()

    pd.DataFrame(results).to_csv("outputs/constraint_tests.csv", index=False)
    print(pd.DataFrame(results).to_string(index=False))


def main():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    con = connect()

    with open("schema.sql", encoding="utf-8") as f:
        con.executescript(f.read())

    load_table(
        con, "plans", "data/plans.csv",
        ["plan_id", "plan_name", "line", "monthly_price_inr", "data_cap_gb"]
    )

    load_table(
        con, "subscribers", "data/clean/subscribers.csv",
        ["subscriber_id", "name", "phone", "city", "plan_id", "contract",
         "tenure_months", "monthly_charges_inr", "support_calls_30d",
         "autopay", "signup_date", "cancellation_reason",
         "retention_offer_declined", "churned"],
        {
            "tenure_months": int,
            "support_calls_30d": int,
            "monthly_charges_inr": float,
            "autopay": lambda x: 1 if x == "Yes" else 0,
            "retention_offer_declined": int,
            "churned": int
        }
    )

    load_table(
        con, "agents", "data/agents.csv",
        ["agent_id", "agent_name", "city", "hours_before", "hours_after"],
        {"hours_before": float, "hours_after": float}
    )

    load_table(
        con, "tickets", "data/clean/tickets.csv",
        ["ticket_id", "subscriber_id", "created_at", "category",
         "channel", "priority", "city", "agent_id", "resolution_hours", "text"],
        {"resolution_hours": lambda x: float(x) if x else None}
    )

    load_table(
        con, "monthly_usage", "data/clean/monthly_usage.csv",
        ["subscriber_id", "month", "data_gb"],
        {"data_gb": float}
    )

    tables = ["plans", "subscribers", "agents", "tickets", "monthly_usage"]
    counts = []

    for table in tables:
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        counts.append({"table": table, "rows": n})

    pd.DataFrame(counts).to_csv("outputs/db_counts.csv", index=False)

    run_constraint_tests(con)
    con.close()
    print("Database created and loaded.")
    print(pd.DataFrame(counts).to_string(index=False))

if __name__ == "__main__":
    main()
