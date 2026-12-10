"""Research Track C — Paired Statistical Significance Comparison for ISLES-2022 3D Models.

Compares two held-out 50-patient evaluation JSON reports (e.g., ResUNet3D vs HybridResUNet3DViT,
or DWI+ADC vs DWI+ADC+FLAIR) using paired Wilcoxon signed-rank tests and Bootstrap 95% CIs.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np

BHSD_DIR = Path(__file__).resolve().parents[1] / "bhsd"
if str(BHSD_DIR) not in sys.path:
    sys.path.insert(0, str(BHSD_DIR))

from research_stats import bootstrap_ci, wilcoxon_paired_test  # noqa: E402


def compare_eval_reports(baseline_doc: dict[str, Any], proposed_doc: dict[str, Any]) -> dict[str, Any]:
    base_cases = {c["subject_id"]: c for c in baseline_doc["per_case"]}
    prop_cases = {c["subject_id"]: c for c in proposed_doc["per_case"]}
    common_ids = sorted(set(base_cases) & set(prop_cases))
    if not common_ids:
        raise ValueError("No overlapping subject_ids found between the two evaluation reports")

    metrics_out: dict[str, Any] = {}
    for metric in ("dice", "iou", "lesion_f1", "hd95_mm", "abs_volume_diff_ml", "brier_score"):
        a_vals, b_vals = [], []
        for sid in common_ids:
            va = base_cases[sid].get(metric)
            vb = prop_cases[sid].get(metric)
            if va is not None and vb is not None:
                a_vals.append(float(va))
                b_vals.append(float(vb))
        if not a_vals:
            continue
        a_arr = np.asarray(a_vals, dtype=np.float64)
        b_arr = np.asarray(b_vals, dtype=np.float64)
        metrics_out[metric] = {
            "n_paired_cases": len(a_vals),
            "baseline_ci95": bootstrap_ci(a_arr),
            "proposed_ci95": bootstrap_ci(b_arr),
            "wilcoxon_test": wilcoxon_paired_test(a_arr, b_arr),
        }

    return {
        "common_subjects": len(common_ids),
        "baseline_arch": baseline_doc.get("arch", "baseline"),
        "baseline_sequences": baseline_doc.get("sequences"),
        "proposed_arch": proposed_doc.get("arch", "proposed"),
        "proposed_sequences": proposed_doc.get("sequences"),
        "metrics": metrics_out,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Paired Wilcoxon significance test for ISLES-2022 evaluations")
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--proposed", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, default=None)
    parser.add_argument("--output-md", type=Path, default=None)
    args = parser.parse_args()

    base_doc = json.loads(args.baseline.read_text(encoding="utf-8"))
    prop_doc = json.loads(args.proposed.read_text(encoding="utf-8"))
    report = compare_eval_reports(base_doc, prop_doc)

    if args.output_json:
        args.output_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# ISLES-2022 Paired Statistical Significance Report (Wilcoxon Signed-Rank)",
        "",
        f"- **Baseline:** `{report['baseline_arch']}` ({report['baseline_sequences']})",
        f"- **Proposed:** `{report['proposed_arch']}` ({report['proposed_sequences']})",
        f"- **Paired Held-Out Patients:** {report['common_subjects']}",
        "",
        "| Metric | Baseline Mean (95% CI) | Proposed Mean (95% CI) | Δ (Prop - Base) | Wilcoxon p-value | Significant (p<0.05) |",
        "|---|---:|---:|---:|---:|:---:|",
    ]
    for m_name, m_data in report["metrics"].items():
        b_ci = m_data["baseline_ci95"]
        p_ci = m_data["proposed_ci95"]
        wt = m_data["wilcoxon_test"]
        sig = "YES" if wt["significant_p05"] else "no"
        lines.append(
            f"| `{m_name}` | {b_ci['mean']:.4f} [{b_ci['ci_low']:.4f}, {b_ci['ci_high']:.4f}] | "
            f"{p_ci['mean']:.4f} [{p_ci['ci_low']:.4f}, {p_ci['ci_high']:.4f}] | "
            f"{wt['mean_diff_b_minus_a']:+.4f} | {wt['p_value']:.5f} | {sig} |"
        )
    md_text = "\n".join(lines) + "\n"
    if args.output_md:
        args.output_md.write_text(md_text, encoding="utf-8")
    print(md_text)


if __name__ == "__main__":
    main()
