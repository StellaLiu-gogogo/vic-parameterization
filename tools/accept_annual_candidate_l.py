#!/usr/bin/env python3
"""Aggregate annual Candidate-L QA and plot the area time series."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--figure", type=Path, required=True)
    parser.add_argument("--summary-prefix", default="annual_candidate_L_")
    parser.add_argument(
        "--temporal-option",
        default="A: linear 2000-2015 snapshots; hold 2015 through 2022",
    )
    args = parser.parse_args()
    for path in (args.output, args.figure):
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
    records = []
    for year in range(2003, 2023):
        path = args.summary_root / f"{args.summary_prefix}{year}.json"
        record = json.loads(path.read_text())
        if record["year"] != year or record["maximum_protected_class_change"] != 0:
            raise ValueError(f"annual QA failure for {year}")
        if record["maximum_raw_fraction_conservation_error"] > 3.1e-7 or record["maximum_cv_closure_error"] > 3.0e-7:
            raise ValueError(f"annual closure failure for {year}")
        records.append(record)
    report = {
        "status": "passed_parameter_generation_qa_pending_vic_smoke_test",
        "years": [record["year"] for record in records],
        "temporal_option": args.temporal_option,
        "protected_class_policy": "forest wetland urban unchanged",
        "records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    partial = args.output.with_suffix(args.output.suffix + ".partial")
    partial.write_text(json.dumps(report, indent=2) + "\n")
    partial.replace(args.output)

    years = [record["year"] for record in records]
    requested = [record["requested_increment_area_ha"] / 1.0e6 for record in records]
    realized = [record["realized_increment_area_ha"] / 1.0e6 for record in records]
    unmet = [record["unmet_increment_area_ha"] / 1.0e6 for record in records]
    low = [record["low_vegetation_donor_area_ha"] / 1.0e6 for record in records]
    barren = [record["barren_donor_area_ha"] / 1.0e6 for record in records]
    fig, axes = plt.subplots(1, 2, figsize=(14, 5), constrained_layout=True)
    axes[0].plot(years, requested, "o-", label="Requested increment", color="#31572c")
    axes[0].plot(years, realized, "o-", label="Realized increment", color="#90a955")
    axes[0].plot(years, unmet, "o-", label="Unmet", color="#b2182b")
    axes[0].set(ylabel="Area (Mha)", xlabel="Year", title="Candidate-L cropland reconciliation")
    axes[0].legend(frameon=False)
    axes[1].stackplot(years, low, barren, labels=("Low vegetation donor", "Barren donor"), colors=("#4f772d", "#dda15e"))
    axes[1].set(ylabel="Realized donor area (Mha)", xlabel="Year", title="Source of realized increment")
    axes[1].legend(frameon=False, loc="upper left")
    for axis in axes:
        axis.grid(alpha=0.2)
        axis.set_xticks(years[::2])
    args.figure.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.figure, dpi=180)
    plt.close(fig)
    print(f"wrote {args.output} and {args.figure}")


if __name__ == "__main__":
    main()
