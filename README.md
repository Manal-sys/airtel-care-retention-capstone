# Airtel Care and Retention Desk

## Project Overview

This project builds and evaluates a customer-care and retention solution using synthetic telecom data. It covers data ingestion and cleaning, relational database analysis, statistical testing, churn prediction, and a grounded care assistant.

All data used in this project is synthetic. No real Airtel customer records or policies are used.

## How to Run

Run the following commands from the repository root, in order:

```bash
python generate_data.py
python part_a_ingest.py
python schema_check.py
python part_a_clean.py
python build_db.py
python part_b_reconcile.py
python part_c_stats.py
pytest -q tests/test_charts.py
python part_d_model.py
python part_e_extract.py
python rag.py
python guards.py
pytest -q tests/test_app.py
python part_e_queue.py
```

Start the care assistant with:

```bash
streamlit run app.py
```

*We will verify and adjust this command list against the final scripts before treating it as complete.*

## Part A — Data Ingestion and Cleaning

### A-1. Data ingestion
[Add measured ingestion results and explain the API pagination, retries and audit.]

### A-2. Imputation trade-off
[Compare the imputation alternatives using measured results. State the selected method and its cost.]

### A-3. Validation
[Describe validation checks and the results produced.]

### A-4. Cleaning
[Summarise the cleaning process and the final cleaned datasets.]

## Part B — Relational Database and SQL

### B-1. Database design trade-off
[Explain the database design choices and measured comparison.]

### B-2. SQL analysis
[Summarise the nine SQL query results.]

### B-3. Reconciliation
[Explain the reconciliation checks and their results.]

## Part C — Statistical Analysis

### C-1. Descriptive statistics and sampling
[Add measured results.]

### C-2. Statistical trade-off
[Compare the alternatives and explain the choice.]

### C-3. Hypothesis testing
[Report the five tests, statistics and conclusions.]

### C-4. Visualisation and outliers trade-off
[Explain the chart and outlier choices using measured results.]

## Part D — Churn Prediction

### D-1. Data leakage
[Identify leaked columns, explain why they leak information, and describe a production check.]

### D-2. Model comparison
[State the selected model, rejected alternatives, measured results and trade-offs.]

### D-3. Imbalance strategy
[Explain the selected strategy using the measured comparison.]

### D-4. Threshold selection
[Report the selected threshold, net value and comparison with the F1-optimal threshold.]

### D-5. Model coefficients
[Explain two business actions suggested by coefficient signs and what the coefficients cannot prove.]

## Part E — Care Assistant

### E-1. Validated extraction
[Compare max_attempts 1, 2 and 3. Explain the selected setting and prompt-cleaning results.]

### E-2. Grounded retrieval
[Explain the selected retrieval configuration, measured results and limitations.]

### E-3. Guard rails
[Explain what each guard prevents and what it cannot prevent. Include prompt-ablation results.]

### E-4. Priority queue
[Compare the urgency-only and risk-aware queues using measured churn rates and lift.]

## Trade-off Ledger

| ID | Alternatives compared | Measured numbers and file | Choice | What it costs |
|---|---|---|---|---|
| A-2 | [To complete] | [To complete] | [To complete] | [To complete] |
| B-1 | [To complete] | [To complete] | [To complete] | [To complete] |
| C-2 | [To complete] | [To complete] | [To complete] | [To complete] |
| C-4 | [To complete] | [To complete] | [To complete] | [To complete] |
| D-2 | [To complete] | [To complete] | [To complete] | [To complete] |
| D-3 | [To complete] | [To complete] | [To complete] | [To complete] |
| D-4 | [To complete] | [To complete] | [To complete] | [To complete] |
| E-1 | [To complete] | [To complete] | [To complete] | [To complete] |
| E-2 | [To complete] | [To complete] | [To complete] | [To complete] |
| E-4 | [To complete] | [To complete] | [To complete] | [To complete] |

## Decision Memo

[Write a maximum 250-word memo explaining what should be presented to the care team, supported by measured results. Include the selected churn threshold and model, extraction retry setting, retrieval configuration, and three major risks of trusting the system. Explicitly acknowledge the synthetic data and stand-in language and embedding models.]
