"""Research Track C statistical evaluation & publication-grade figure utilities.

Provides:
- Expected Calibration Error (ECE), Maximum Calibration Error (MCE), Brier Score
- Post-hoc Temperature Scaling (T*) optimization via bounded NLL minimization
- Bootstrap 95% Confidence Intervals (stratified/nonparametric)
- Exact McNemar's test (paired classifier comparison: Hybrid vs CNN-only / ViT-only)
- Paired Wilcoxon signed-rank test (per-case AUROC / F1 / Dice / Pointing Game comparison)
- Publication-ready Matplotlib charts (Ablation bar chart, ROC curves, Confusion Matrix,
  Reliability Diagram, and Grad-CAM vs Ground-Truth Mask localization grid).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import minimize_scalar
from scipy.stats import binomtest, wilcoxon


def fit_temperature_scaling(
    logits: np.ndarray,
    targets: np.ndarray,
    task_mode: str = "single_class",
) -> float:
    """Fit post-hoc scalar temperature T* > 0 minimizing validation NLL."""
    z = np.asarray(logits, dtype=np.float64)
    y = np.asarray(targets)
    if z.shape[0] < 4:
        return 1.0

    def nll(temp: float) -> float:
        t = max(0.05, float(temp))
        zt = z / t
        if task_mode == "single_class":
            zt_shift = zt - np.max(zt, axis=1, keepdims=True)
            log_probs = zt_shift - np.log(np.sum(np.exp(zt_shift), axis=1, keepdims=True))
            yi = y.astype(np.int64)
            return float(-np.mean(log_probs[np.arange(len(yi)), yi]))
        yf = y.astype(np.float64)
        loss = np.maximum(zt, 0.0) - zt * yf + np.log1p(np.exp(-np.abs(zt)))
        return float(np.mean(loss))

    res = minimize_scalar(nll, bounds=(0.15, 5.0), method="bounded")
    return float(np.clip(res.x, 0.15, 5.0)) if res.success and math.isfinite(res.x) else 1.0


def compute_calibration_metrics(
    probs: np.ndarray,
    targets: np.ndarray,
    task_mode: str = "single_class",
    n_bins: int = 10,
) -> dict[str, Any]:
    """Compute ECE, MCE, Brier score, and reliability bin coordinates."""
    p = np.asarray(probs, dtype=np.float64)
    y = np.asarray(targets)

    if task_mode == "single_class":
        yi = y.astype(np.int64)
        conf = np.max(p, axis=1)
        pred = np.argmax(p, axis=1)
        correct = (pred == yi).astype(np.float64)
        one_hot = np.zeros_like(p)
        one_hot[np.arange(len(yi)), yi] = 1.0
        brier = float(np.mean(np.sum((p - one_hot) ** 2, axis=1)))
    else:
        yf = y.astype(np.float64).reshape(-1)
        pf = p.reshape(-1)
        conf = np.where(pf >= 0.5, pf, 1.0 - pf)
        correct = ((pf >= 0.5).astype(np.float64) == yf).astype(np.float64)
        brier = float(np.mean((pf - yf) ** 2))

    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    mce = 0.0
    bins: list[dict[str, float | int]] = []
    n_total = max(1, len(conf))

    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        in_bin = (conf >= lo) & (conf <= hi if i == n_bins - 1 else conf < hi)
        cnt = int(np.sum(in_bin))
        if cnt > 0:
            avg_conf = float(np.mean(conf[in_bin]))
            avg_acc = float(np.mean(correct[in_bin]))
            gap = abs(avg_acc - avg_conf)
            ece += (cnt / n_total) * gap
            mce = max(mce, gap)
        else:
            avg_conf = float(0.5 * (lo + hi))
            avg_acc = 0.0
            gap = 0.0
        bins.append(
            {
                "bin_low": round(float(lo), 2),
                "bin_high": round(float(hi), 2),
                "count": cnt,
                "mean_confidence": round(avg_conf, 4),
                "empirical_accuracy": round(avg_acc, 4),
                "gap": round(gap, 4),
            }
        )

    return {
        "ece": round(float(ece), 5),
        "mce": round(float(mce), 5),
        "brier_score": round(float(brier), 5),
        "bins": bins,
    }


def bootstrap_ci(
    values: np.ndarray,
    n_boot: int = 1000,
    alpha: float = 0.05,
    seed: int = 20261028,
) -> dict[str, float]:
    """Nonparametric bootstrap 95% confidence interval for a per-sample metric array."""
    arr = np.asarray(values, dtype=np.float64)
    if arr.size == 0:
        return {"mean": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    if arr.size == 1:
        v = float(arr[0])
        return {"mean": round(v, 4), "ci_low": round(v, 4), "ci_high": round(v, 4)}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, arr.size, size=(n_boot, arr.size))
    means = np.mean(arr[idx], axis=1)
    lo = float(np.percentile(means, 100.0 * (alpha / 2.0)))
    hi = float(np.percentile(means, 100.0 * (1.0 - alpha / 2.0)))
    return {
        "mean": round(float(np.mean(arr)), 4),
        "ci_low": round(lo, 4),
        "ci_high": round(hi, 4),
    }


def mcnemar_exact_test(
    correct_model_a: np.ndarray,
    correct_model_b: np.ndarray,
) -> dict[str, Any]:
    """Two-sided exact McNemar test comparing paired binary correctness of Model A vs Model B."""
    a = np.asarray(correct_model_a, dtype=bool)
    b = np.asarray(correct_model_b, dtype=bool)
    assert a.shape == b.shape, "Paired McNemar arrays must have identical length"
    n01 = int(np.sum((~a) & b))  # A wrong, B right
    n10 = int(np.sum(a & (~b)))  # A right, B wrong
    n_disc = n01 + n10
    if n_disc == 0:
        p_val = 1.0
    else:
        p_val = float(binomtest(min(n01, n10), n=n_disc, p=0.5, alternative="two-sided").pvalue)
    return {
        "n_samples": int(a.size),
        "a_only_correct": n10,
        "b_only_correct": n01,
        "discordant_pairs": n_disc,
        "p_value": round(p_val, 6),
        "significant_p05": bool(p_val < 0.05),
    }


def wilcoxon_paired_test(scores_a: np.ndarray, scores_b: np.ndarray) -> dict[str, Any]:
    """Paired Wilcoxon signed-rank test on continuous per-sample/per-case scores (A vs B)."""
    a = np.asarray(scores_a, dtype=np.float64)
    b = np.asarray(scores_b, dtype=np.float64)
    assert a.shape == b.shape, "Paired Wilcoxon arrays must have identical length"
    diff = b - a
    nonzero = diff[np.abs(diff) > 1e-12]
    if nonzero.size < 3:
        return {
            "n_pairs": int(a.size),
            "mean_diff_b_minus_a": round(float(np.mean(diff)), 5) if a.size else 0.0,
            "statistic": None,
            "p_value": 1.0,
            "significant_p05": False,
        }
    stat, p_val = wilcoxon(nonzero, alternative="two-sided")
    return {
        "n_pairs": int(a.size),
        "mean_diff_b_minus_a": round(float(np.mean(diff)), 5),
        "statistic": round(float(stat), 4),
        "p_value": round(float(p_val), 6),
        "significant_p05": bool(p_val < 0.05),
    }


def compare_ablation_models(
    model_results: dict[str, dict[str, Any]],
    proposed_key: str = "hybrid_moe_guided",
) -> dict[str, Any]:
    """Run paired statistical significance tests comparing the proposed model against every baseline."""
    if proposed_key not in model_results:
        return {}
    prop = model_results[proposed_key]
    comparisons: dict[str, Any] = {}
    for name, res in model_results.items():
        if name == proposed_key:
            continue
        entry: dict[str, Any] = {}
        if "sample_correct" in prop and "sample_correct" in res:
            entry["mcnemar_accuracy"] = mcnemar_exact_test(
                np.asarray(res["sample_correct"]), np.asarray(prop["sample_correct"])
            )
        if "sample_cam_energy" in prop and "sample_cam_energy" in res:
            a_e = np.asarray(res["sample_cam_energy"], dtype=np.float64)
            b_e = np.asarray(prop["sample_cam_energy"], dtype=np.float64)
            if a_e.shape == b_e.shape and a_e.size > 0:
                entry["wilcoxon_gradcam_energy"] = wilcoxon_paired_test(a_e, b_e)
        comparisons[f"{proposed_key}_vs_{name}"] = entry
    return comparisons


def save_publication_figures(
    ablation_summary: dict[str, dict[str, Any]],
    out_dir: Path,
    class_names: list[str],
    visual_samples: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Generate clean publication-ready PNG figures for thesis & research papers."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return []

    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []

    # 1. Ablation Comparison Bar Chart (Accuracy / Macro F1 / Macro AUROC / Grad-CAM Pointing Game)
    models = list(ablation_summary.keys())
    if models:
        metrics_keys = [
            ("accuracy", "Accuracy"),
            ("macro_f1", "Macro F1"),
            ("macro_auroc", "Macro AUROC"),
            ("gradcam_pointing_game_hit_rate", "Grad-CAM Pointing"),
        ]
        x = np.arange(len(models))
        width = 0.19
        fig, ax = plt.subplots(figsize=(10, 5.2), dpi=180)
        palette = ["#38bdf8", "#818cf8", "#34d399", "#f59e0b"]
        for i, (m_key, m_label) in enumerate(metrics_keys):
            vals = [float(ablation_summary[m].get(m_key) or 0.0) for m in models]
            bars = ax.bar(x + (i - 1.5) * width, vals, width, label=m_label, color=palette[i])
            for bar, v in zip(bars, vals):
                ax.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    v + 0.012,
                    f"{v:.2f}",
                    ha="center",
                    va="bottom",
                    fontsize=7.5,
                )
        ax.set_ylim(0.0, 1.12)
        ax.set_xticks(x)
        ax.set_xticklabels(models, rotation=12, ha="right", fontsize=9)
        ax.set_ylabel("Score")
        ax.set_title("NeuroStroke AI — Hybrid CNN + ViT Ablation Benchmark (BHSD CT)")
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.14))
        fig.tight_layout()
        p1 = out_dir / "fig_ablation_comparison.png"
        fig.savefig(p1, bbox_inches="tight")
        plt.close(fig)
        saved.append(str(p1))

    # 2. Calibration Reliability Diagram for each model
    fig, ax = plt.subplots(figsize=(6.2, 5.6), dpi=180)
    ax.plot([0, 1], [0, 1], "k--", linewidth=1.2, label="Perfect Calibration")
    colors = ["#ef4444", "#3b82f6", "#a855f7", "#10b981"]
    plotted = False
    for idx, (m_name, m_res) in enumerate(ablation_summary.items()):
        cal = m_res.get("calibration_after_T") or m_res.get("calibration_before_T")
        if not cal or "bins" not in cal:
            continue
        valid = [b for b in cal["bins"] if b["count"] > 0]
        if not valid:
            continue
        xs = [b["mean_confidence"] for b in valid]
        ys = [b["empirical_accuracy"] for b in valid]
        ax.plot(
            xs,
            ys,
            marker="o",
            linewidth=2.0,
            color=colors[idx % len(colors)],
            label=f"{m_name} (ECE={cal['ece']:.3f})",
        )
        plotted = True
    if plotted:
        ax.set_xlabel("Predicted Confidence")
        ax.set_ylabel("Empirical Accuracy")
        ax.set_title("Reliability Diagram (Post-Hoc Temperature Scaling)")
        ax.set_xlim(0.0, 1.0)
        ax.set_ylim(0.0, 1.0)
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.legend(loc="lower right", fontsize=8.5)
        fig.tight_layout()
        p2 = out_dir / "fig_reliability_diagram.png"
        fig.savefig(p2, bbox_inches="tight")
        saved.append(str(p2))
    plt.close(fig)

    # 3. Grad-CAM vs Ground-Truth Mask Visual Grid (up to 5 samples)
    if visual_samples:
        n_rows = min(5, len(visual_samples))
        fig, axes = plt.subplots(n_rows, 4, figsize=(12, 3.0 * n_rows), dpi=160)
        if n_rows == 1:
            axes = np.expand_dims(axes, axis=0)
        col_titles = ["CT Brain Window", "Ground-Truth Mask", "Hybrid Grad-CAM", "Aux Lesion Map"]
        for r in range(n_rows):
            item = visual_samples[r]
            brain = item["brain"]
            gt = item["gt_mask"]
            cam = item["fused_cam"]
            aux = item.get("aux_mask")
            lbl_txt = f"GT: {item['gt_label']}\nPred: {item['pred_label']}\n(C={item['w_cnn']:.2f}, V={item['w_vit']:.2f})"

            axes[r, 0].imshow(brain, cmap="gray")
            axes[r, 0].set_ylabel(lbl_txt, fontsize=8.0, rotation=0, labelpad=48, va="center", ha="right")
            axes[r, 1].imshow(brain, cmap="gray")
            axes[r, 1].imshow(np.ma.masked_where(gt <= 0, gt), cmap="Reds", alpha=0.65, vmin=0, vmax=1)
            axes[r, 2].imshow(brain, cmap="gray")
            axes[r, 2].imshow(cam, cmap="jet", alpha=0.45, vmin=0, vmax=1)
            axes[r, 3].imshow(brain, cmap="gray")
            if aux is not None:
                axes[r, 3].imshow(aux, cmap="magma", alpha=0.55, vmin=0, vmax=1)
            for c in range(4):
                axes[r, c].set_xticks([])
                axes[r, c].set_yticks([])
                if r == 0:
                    axes[r, c].set_title(col_titles[c], fontsize=9.5, fontweight="bold")
        fig.tight_layout()
        p3 = out_dir / "fig_gradcam_localization_grid.png"
        fig.savefig(p3, bbox_inches="tight")
        plt.close(fig)
        saved.append(str(p3))

    return saved


def write_markdown_ablation_table(
    ablation_summary: dict[str, dict[str, Any]],
    significance: dict[str, Any],
    out_path: Path,
) -> None:
    """Export thesis-ready Markdown table comparing all models + p-values."""
    lines = [
        "# NeuroStroke AI — BHSD Hybrid CNN + ViT Ablation & Research Report",
        "",
        "| Model Architecture | Accuracy | Macro F1 | Macro AUROC | ECE (after T*) | Grad-CAM Pointing | Energy-in-Mask | Mean JS Disagreement |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, m in ablation_summary.items():
        cal = m.get("calibration_after_T") or {}
        lines.append(
            f"| `{name}` | {m.get('accuracy', 0):.4f} | {m.get('macro_f1', 0):.4f} | "
            f"{m.get('macro_auroc') or 0:.4f} | {cal.get('ece', 0):.4f} | "
            f"{m.get('gradcam_pointing_game_hit_rate', 0):.4f} | "
            f"{m.get('gradcam_mean_energy_inside_mask') or 0:.4f} | "
            f"{m.get('mean_disagreement_js', 0):.4f} |"
        )
    if significance:
        lines.extend(["", "## Paired Statistical Significance Tests", "", "```json", json.dumps(significance, indent=2), "```"])
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
