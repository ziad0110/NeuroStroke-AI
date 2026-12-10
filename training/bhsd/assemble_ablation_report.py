"""Assemble full Research Track C Ablation Report + McNemar/Wilcoxon tests + PNG figures from saved checkpoints.

Allows resuming/evaluating all 4 models (`cnn_only`, `vit_only`, `hybrid_concat`, `hybrid_moe_guided`)
without retraining previously completed checkpoints.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

import torch
from torch.utils.data import DataLoader

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_SERVICE_ROOT = REPO_ROOT / "services" / "model-service"
SCRIPT_DIR = Path(__file__).resolve().parent
for p in (str(MODEL_SERVICE_ROOT), str(SCRIPT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from model_service.hybrid_ct import BHSD_CLASS_NAMES, HybridStrokeNet  # noqa: E402
from research_stats import (  # noqa: E402
    compare_ablation_models,
    save_publication_figures,
    write_markdown_ablation_table,
)
from train_bhsd_hybrid import (  # noqa: E402
    BhsdHybridDataset,
    _build_slice_manifest_and_cache,
    evaluate_model_comprehensive,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Assemble BHSD 4-model ablation report from saved .pt files")
    parser.add_argument("--models-dir", type=Path, default=REPO_ROOT / "data" / "models" / "bhsd_hybrid")
    parser.add_argument("--zip-path", type=Path, default=REPO_ROOT / "data" / "datasets" / "bhsd" / "label_192.zip")
    parser.add_argument(
        "--csv-path",
        type=Path,
        default=REPO_ROOT / "docs" / "dataset-report" / "BHSD_single_class_candidate" / "single_class_slices.csv",
    )
    parser.add_argument("--split-path", type=Path, default=SCRIPT_DIR / "bhsd_split_v1.json")
    parser.add_argument("--cache-dir", type=Path, default=REPO_ROOT / "data" / "bhsd_hybrid_cache")
    parser.add_argument("--task", choices=["single_class", "multilabel_full"], default="single_class")
    parser.add_argument("--input-mode", choices=["3window", "25d_5ch"], default="3window")
    parser.add_argument("--img-size", type=int, default=224)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()

    split_doc = json.loads(args.split_path.read_text(encoding="utf-8"))
    test_vols = split_doc["holdout"]["splits"]["test"]
    cache_subdir = args.cache_dir / f"{args.task}_{args.input_mode}_{args.img_size}"
    vol_records = _build_slice_manifest_and_cache(
        zip_path=args.zip_path,
        split_doc=split_doc,
        single_class_csv=args.csv_path,
        cache_dir=args.cache_dir,
        volumes_needed=test_vols,
        task_mode=args.task,
        input_mode=args.input_mode,
        img_size=args.img_size,
    )
    test_records = [r for v in test_vols for r in vol_records.get(v, [])]
    test_ds = BhsdHybridDataset(test_records, cache_subdir, task_mode=args.task, augment=False)
    test_loader = DataLoader(test_ds, batch_size=args.batch_size, shuffle=False, num_workers=0)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    arch_order = ["cnn_only", "vit_only", "hybrid_concat", "hybrid_moe_guided"]
    results: dict[str, dict[str, Any]] = {}
    flagship_vis: list[dict[str, Any]] = []

    for arch_mode in arch_order:
        pt_path = args.models_dir / f"bhsd_{arch_mode}_{args.task}.pt"
        if not pt_path.is_file():
            print(f"[SKIP] Missing checkpoint: {pt_path}")
            continue
        ckpt = torch.load(pt_path, map_location="cpu", weights_only=True)
        cfg = ckpt["config"]
        model = HybridStrokeNet(
            arch_mode=cfg["arch_mode"],
            task_mode=cfg["task_mode"],
            num_classes=int(cfg["num_classes"]),
            in_chans=int(cfg["in_chans"]),
            cnn_backbone=str(cfg["cnn_backbone"]),
            vit_backbone=str(cfg["vit_backbone"]),
            embed_dim=int(cfg["embed_dim"]),
            dropout=float(cfg["dropout"]),
            pretrained=False,
            img_size=int(cfg["img_size"]),
            use_mask_decoder=bool(cfg.get("use_mask_decoder", False)),
        ).to(device)
        model.load_state_dict(ckpt["state_dict"])
        opt_temp = float(cfg.get("temperature", 1.0))

        print(f"Evaluating saved checkpoint: {pt_path.name} (T*={opt_temp:.3f}) on {len(test_ds)} test slices...")
        res, _, _, vis = evaluate_model_comprehensive(
            model,
            test_loader,
            device,
            task_mode=args.task,
            temperature=opt_temp,
            enable_tta=True,
            compute_gradcam=True,
            max_gradcam_samples=0,
            collect_visual_samples=5 if arch_mode == "hybrid_moe_guided" else 0,
        )
        res["arch_mode"] = arch_mode
        results[arch_mode] = res
        if vis:
            flagship_vis = vis
        print(
            f"  => [{arch_mode}] acc={res['accuracy']:.4f} | f1={res['macro_f1']:.4f} | "
            f"auroc={res['macro_auroc']} | ECE={res['calibration_after_T']['ece']:.4f} | "
            f"GradCAM_hit={res['gradcam_pointing_game_hit_rate']:.4f} | "
            f"Energy={res['gradcam_mean_energy_inside_mask']} | AuxDice={res['aux_mask_dice_mean']}"
        )

    proposed_key = "hybrid_moe_guided" if "hybrid_moe_guided" in results else list(results.keys())[-1]
    significance = compare_ablation_models(results, proposed_key=proposed_key)
    report_doc = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "split_sha256": split_doc["sha256"],
        "task_mode": args.task,
        "input_mode": args.input_mode,
        "models": {
            k: {mk: mv for mk, mv in v.items() if mk not in ("sample_correct", "sample_cam_energy")}
            for k, v in results.items()
        },
        "statistical_significance": significance,
    }
    json_path = args.models_dir / f"ablation_report_{args.task}.json"
    md_path = args.models_dir / f"ablation_report_{args.task}.md"
    json_path.write_text(json.dumps(report_doc, indent=2) + "\n", encoding="utf-8")
    write_markdown_ablation_table(results, significance, md_path)
    figs = save_publication_figures(results, args.models_dir / "figures", BHSD_CLASS_NAMES, flagship_vis)
    print(f"\nAssembled full report: {md_path}")
    print(f"Saved {len(figs)} publication figures: {figs}")


if __name__ == "__main__":
    main()
