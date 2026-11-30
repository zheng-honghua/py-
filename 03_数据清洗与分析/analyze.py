"""Summarize the cleaned snapshot for the report and the dashboard."""
from collections import Counter
import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent


def summarize(data):
    valid_salary = data.dropna(subset=["salary_mid_usd"])
    paired = valid_salary.dropna(subset=["experience_min_years"])
    skills = Counter(skill for item in data["skills"].dropna() for skill in item.split(";") if skill)
    monthly = [
        {"month": month, "posts": len(rows), "ai": int(rows["category"].eq("AI / ML").sum()),
         "salary_n": int(rows["salary_mid_usd"].count())}
        for month, rows in data.groupby("thread_month")
    ]
    salary_by_category = [
        {"category": category, "posts": len(rows), "salary_n": int(rows["salary_mid_usd"].count()),
         "median": rows["salary_mid_usd"].median() if rows["salary_mid_usd"].count() else None}
        for category, rows in data.groupby("category")
    ]
    correlation = paired["experience_min_years"].corr(paired["salary_mid_usd"]) if len(paired) > 2 else None
    return {
        "posts": len(data), "ai": int(data["category"].eq("AI / ML").sum()),
        "salary_n": len(valid_salary),
        "salary_median": valid_salary["salary_mid_usd"].median() if len(valid_salary) else None,
        "salary_p25": valid_salary["salary_mid_usd"].quantile(.25) if len(valid_salary) else None,
        "salary_p75": valid_salary["salary_mid_usd"].quantile(.75) if len(valid_salary) else None,
        "mode_counts": {str(k): int(v) for k, v in data["work_mode"].value_counts().items()},
        "monthly": monthly, "salary_by_category": salary_by_category, "skills": skills.most_common(15),
        "experience_n": int(data["experience_min_years"].count()),
        "paired_n": len(paired), "experience_salary_pearson": None if pd.isna(correlation) else correlation,
    }


def main():
    data = pd.read_csv(HERE / "clean_data.csv")
    summary = summarize(data)
    (HERE / "eda_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (HERE / "eda_describe.csv").write_text(data.describe(include="all").to_csv(), encoding="utf-8-sig")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
