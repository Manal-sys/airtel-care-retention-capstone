SCHEMA = {
    "subscriber_id": {"type": "str", "required": True},
    "plan_id": {
        "type": "str",
        "required": True,
        "allowed": ["P01", "P02", "P03", "P04", "P05", "P06", "P07", "P08"]
    },
    "contract": {
        "type": "str",
        "required": True,
        "allowed": ["month-to-month", "one-year", "two-year"]
    },
    "tenure_months": {
        "type": "int",
        "required": True,
        "min": 1,
        "max": 72
    },
    "monthly_charges_inr": {
        "type": "float",
        "required": True,
        "min": 1,
        "max": 3000
    },
    "support_calls_30d": {
        "type": "int",
        "required": True,
        "min": 0,
        "max": 20
    },
    "autopay": {
        "type": "str",
        "required": True,
        "allowed": ["Yes", "No"]
    }
}


def safe_int(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def safe_float(value):
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def validate_record(record, schema):
    violations = []

    for field, rules in schema.items():
        value = record.get(field, "")

        if str(value).strip() in ("", "NA", "null", "None"):
            if rules.get("required"):
                violations.append((field, "required"))
            continue

        value_type = rules.get("type")

        if value_type == "int":
            converted = safe_int(value)
        elif value_type == "float":
            converted = safe_float(value)
        else:
            converted = str(value)

        if converted is None:
            violations.append((field, "type"))
            continue

        if "min" in rules and converted < rules["min"]:
            violations.append((field, "min"))

        if "max" in rules and converted > rules["max"]:
            violations.append((field, "max"))

        if "allowed" in rules and converted not in rules["allowed"]:
            violations.append((field, "allowed"))

    return violations

if __name__ == "__main__":
    from pathlib import Path
    from collections import Counter
    import pandas as pd

    root = Path(__file__).resolve().parent

    raw = pd.read_csv(
        root / "data/raw_subscribers.csv",
        dtype=str,
        keep_default_na=False
    )
    clean = pd.read_csv(
        root / "data/clean/subscribers.csv",
        dtype=str,
        keep_default_na=False
    )

    report = []
    summary = []

    for stage, df in [("raw", raw), ("clean", clean)]:
        counts = Counter()
        rows_with_violations = 0

        for record in df.to_dict(orient="records"):
            violations = validate_record(record, SCHEMA)
            if violations:
                rows_with_violations += 1
            for field, rule in violations:
                counts[(field, rule)] += 1

        for (field, rule), count in sorted(counts.items()):
            report.append({
                "stage": stage,
                "field": field,
                "rule": rule,
                "violations": count
            })

        summary.append({
            "stage": stage,
            "field": "ALL",
            "rule": "rows_with_any_violation",
            "violations": rows_with_violations
        })

    report.extend(summary)

    output = root / "outputs"
    output.mkdir(exist_ok=True)

    pd.DataFrame(
        report,
        columns=["stage", "field", "rule", "violations"]
    ).to_csv(output / "validation_report.csv", index=False)

    print("Validation report created.")

if __name__ == "__main__":
    from pathlib import Path
    from collections import Counter
    import pandas as pd

    root = Path(__file__).resolve().parent

    raw = pd.read_csv(
        root / "data/raw_subscribers.csv",
        dtype=str,
        keep_default_na=False
    )
    clean = pd.read_csv(
        root / "data/clean/subscribers.csv",
        dtype=str,
        keep_default_na=False
    )

    report = []
    summary = []

    for stage, df in [("raw", raw), ("clean", clean)]:
        counts = Counter()
        rows_with_violations = 0

        for record in df.to_dict(orient="records"):
            violations = validate_record(record, SCHEMA)
            if violations:
                rows_with_violations += 1
            for field, rule in violations:
                counts[(field, rule)] += 1

        for (field, rule), count in sorted(counts.items()):
            report.append({
                "stage": stage,
                "field": field,
                "rule": rule,
                "violations": count
            })

        summary.append({
            "stage": stage,
            "field": "ALL",
            "rule": "rows_with_any_violation",
            "violations": rows_with_violations
        })

    report.extend(summary)

    output = root / "outputs"
    output.mkdir(exist_ok=True)

    pd.DataFrame(
        report,
        columns=["stage", "field", "rule", "violations"]
    ).to_csv(output / "validation_report.csv", index=False)

    print("Validation report created.")
