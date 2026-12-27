import pandas as pd
import numpy as np
from pathlib import Path

OUT = Path("outputs")
OUT.mkdir(exist_ok=True)

tickets = pd.read_csv("data/clean/tickets.csv")
closed = tickets.dropna(subset=["resolution_hours"]).copy()

values = closed["resolution_hours"]

print("Closed tickets:", len(closed))
print("Mean:", values.mean())
print("Median:", values.median())

descriptives = pd.DataFrame({
    "metric": [
        "n", "mean", "median", "std_sample",
        "std_population", "skew", "q1", "q3"
    ],
    "value": [
        len(values),
        values.mean(),
        values.median(),
        values.std(ddof=1),
        values.std(ddof=0),
        values.skew(),
        values.quantile(0.25),
        values.quantile(0.75)
    ]
})

descriptives.to_csv(OUT / "descriptives.csv", index=False)
print("\nDescriptive statistics saved!")

q1 = values.quantile(0.25)
q3 = values.quantile(0.75)
iqr = q3 - q1

outlier_rows = []

for k in [1.0, 1.5, 3.0]:
    upper_fence = q3 + k * iqr
    count = (values > upper_fence).sum()
    outlier_rows.append({
        "method": "IQR",
        "parameter": k,
        "count": int(count)
    })

z_scores = (values - values.mean()) / values.std(ddof=0)
z_count = (z_scores.abs() > 3).sum()

outlier_rows.append({
    "method": "z-score",
    "parameter": 3,
    "count": int(z_count)
})

pd.DataFrame(outlier_rows).to_csv(
    OUT / "outliers.csv", index=False
)

print("Outlier statistics saved!")

population_mean = values.mean()
population_city_share = closed["city"].value_counts(normalize=True)

srs = closed.sample(400, random_state=7)

stratified = closed.groupby(
    "city", group_keys=False
).sample(frac=400 / len(closed), random_state=7)

convenience = closed.sort_values(
    ["city", "ticket_id"]
).head(400)

sampling_rows = []

for name, sample in [
    ("srs", srs),
    ("stratified", stratified),
    ("convenience", convenience)
]:
    sample_city_share = sample["city"].value_counts(normalize=True)
    city_tvd = (
        population_city_share.subtract(
            sample_city_share, fill_value=0
        ).abs().sum() / 2
    )

    sampling_rows.append({
        "method": name,
        "n": len(sample),
        "mean_error": abs(
            sample["resolution_hours"].mean() - population_mean
        ),
        "city_tvd": city_tvd
    })

pd.DataFrame(sampling_rows).to_csv(
    OUT / "sampling.csv", index=False
)

print("Sampling results saved!")

rng = np.random.default_rng(42)

sample_means = [
    rng.choice(values, size=50, replace=True).mean()
    for _ in range(500)
]

empirical_sd = np.std(sample_means, ddof=1)
theoretical_se = values.std(ddof=0) / np.sqrt(50)

clt_results = {
    "empirical_sd_of_means": empirical_sd,
    "theoretical_se": theoretical_se,
    "ratio": empirical_sd / theoretical_se,
    "skew_of_means": pd.Series(sample_means).skew(),
    "skew_of_population": values.skew()
}

import json

with open(OUT / "clt.json", "w") as f:
    json.dump(clt_results, f, indent=4)

print("CLT results saved!")

from scipy import stats

# T1: One-sample t-test
x = values.to_numpy()
n = len(x)
t1_stat = (x.mean() - 24) / (x.std(ddof=1) / np.sqrt(n))
t1_p = 2 * stats.t.sf(abs(t1_stat), df=n-1)

# T2: Weekday vs weekend (independent samples)
created = pd.to_datetime(closed["created_at"])
weekday = closed.loc[created.dt.dayofweek < 5, "resolution_hours"].to_numpy()
weekend = closed.loc[created.dt.dayofweek >= 5, "resolution_hours"].to_numpy()

t2_stat = (weekday.mean() - weekend.mean()) / np.sqrt(
    weekday.var(ddof=1)/len(weekday) +
    weekend.var(ddof=1)/len(weekend)
)
t2_p = 2 * stats.t.sf(abs(t2_stat), df=len(weekday)+len(weekend)-2)

hypothesis_rows = [
    {
        "test_id": "T1",
        "description": "One-sample test: mean resolution hours vs 24",
        "statistic": t1_stat,
        "df": n-1,
        "p_value": t1_p,
        "decision": "reject_H0" if t1_p < 0.05 else "fail_to_reject_H0"
    },
    {
        "test_id": "T2",
        "description": "Weekday vs weekend resolution hours",
        "statistic": t2_stat,
        "df": len(weekday)+len(weekend)-2,
        "p_value": t2_p,
        "decision": "reject_H0" if t2_p < 0.05 else "fail_to_reject_H0"
    }
]

print("T1 and T2 calculated!")

# T3: Paired test — hours before vs hours after
agents = pd.read_csv("data/clean/agents.csv")

differences = (
    agents["hours_before"] - agents["hours_after"]
).to_numpy()

t3_stat = differences.mean() / (
    differences.std(ddof=1) / np.sqrt(len(differences))
)

t3_p = 2 * stats.t.sf(
    abs(t3_stat), df=len(differences)-1
)

hypothesis_rows.append({
    "test_id": "T3",
    "description": "Paired test: agent hours before vs after",
    "statistic": t3_stat,
    "df": len(differences)-1,
    "p_value": t3_p,
    "decision": "reject_H0" if t3_p < 0.05 else "fail_to_reject_H0"
})

print("T3 calculated!")

# T4: One-way ANOVA across four metro cities
metro_cities = ["Bengaluru", "Delhi", "Hyderabad", "Mumbai"]

city_groups = [
    closed.loc[
        closed["city"] == city, "resolution_hours"
    ].to_numpy()
    for city in metro_cities
]

t4_stat, t4_p = stats.f_oneway(*city_groups)

hypothesis_rows.append({
    "test_id": "T4",
    "description": "ANOVA: resolution hours across four metro cities",
    "statistic": t4_stat,
    "df": 3,
    "p_value": t4_p,
    "decision": "reject_H0" if t4_p < 0.05 else "fail_to_reject_H0"
})

print("T4 calculated!")

# T5: Chi-square test of channel vs city
contingency = pd.crosstab(
    closed.loc[closed["city"].isin(metro_cities), "city"],
    closed.loc[closed["city"].isin(metro_cities), "channel"]
)

t5_stat, t5_p, t5_df, expected = stats.chi2_contingency(contingency)

hypothesis_rows.append({
    "test_id": "T5",
    "description": "Chi-square: channel mix vs metro city",
    "statistic": t5_stat,
    "df": t5_df,
    "p_value": t5_p,
    "decision": "reject_H0" if t5_p < 0.05 else "fail_to_reject_H0"
})

pd.DataFrame(hypothesis_rows).to_csv(
    OUT / "hypothesis_tests.csv", index=False
)

print("All five hypothesis tests saved!")

# 95% confidence intervals for metro cities
ci_rows = []

for city in metro_cities:
    x = closed.loc[
        closed["city"] == city, "resolution_hours"
    ].to_numpy()

    n = len(x)
    mean = x.mean()
    se = x.std(ddof=1) / np.sqrt(n)
    critical = stats.t.ppf(0.975, df=n-1)

    ci_rows.append({
        "city": city,
        "n": n,
        "mean": mean,
        "ci_low": mean - critical * se,
        "ci_high": mean + critical * se
    })

pd.DataFrame(ci_rows).to_csv(
    OUT / "confidence_intervals.csv", index=False
)

print("Confidence intervals saved!")

# Type I error and power simulation
error_rows = []

population = values.to_numpy()
population_sd = values.std(ddof=0)

for true_mean, sample_size in [
    (24, 40), (28, 40), (24, 160), (28, 160)
]:
    shifted = population + (true_mean - population.mean())
    rng = np.random.default_rng(11)

    critical = stats.t.ppf(0.975, df=sample_size-1)
    rejections = 0

    for _ in range(2000):
        sample = rng.choice(
            shifted, size=sample_size, replace=True
        )
        t_stat = (
            sample.mean() - 24
        ) / (sample.std(ddof=1) / np.sqrt(sample_size))

        if abs(t_stat) > critical:
            rejections += 1

    error_rows.append({
        "true_mean": true_mean,
        "sample_size": sample_size,
        "rejection_rate": rejections / 2000
    })

pd.DataFrame(error_rows).to_csv(
    OUT / "error_rates.csv", index=False
)

print("Error rates saved!")
