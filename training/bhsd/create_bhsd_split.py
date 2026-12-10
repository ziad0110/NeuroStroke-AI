"""Create a deterministic, leak-free, patient-prefix-grouped BHSD split (Holdout + 5-Fold CV).

Scientific safeguards:
- Excludes the 4 geometry-mismatched volumes documented in `docs/dataset-report/BHSD_audit.json`.
- Groups strictly by `candidate_group_prefix` (keeping the 2 repeated-prefix `ID_2db7ee14` volumes together)
  so zero patient/prefix leakage can occur across train, validation, test, or CV folds.
- Uses rarity-aware multi-label stratified assignment so all 5 hemorrhage subtypes (especially rare EDH)
  are balanced across both the 70/15/15 Holdout split and all 5 Cross-Validation folds.
- Records an immutable SHA-256 digest of the exact volume assignments.
"""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import random

REPO_ROOT = Path(__file__).resolve().parents[2]
INVENTORY_PATH = REPO_ROOT / "docs" / "dataset-report" / "BHSD_volume_inventory.json"
OUT_PATH = Path(__file__).resolve().parent / "bhsd_split_v1.json"

CLASS_IDS = [1, 2, 3, 4, 5]
CLASS_NAMES = {
    "1": "epidural",
    "2": "intraparenchymal",
    "3": "intraventricular",
    "4": "subarachnoid",
    "5": "subdural",
}


def _group_volumes(inventory: list[dict]) -> tuple[list[dict], list[str]]:
    excluded: list[str] = []
    by_prefix: dict[str, list[dict]] = defaultdict(list)
    for entry in inventory:
        if not entry.get("image_mask_geometry_matches", False):
            excluded.append(entry["file"])
            continue
        prefix = str(entry["candidate_group_prefix"])
        by_prefix[prefix].append(entry)

    groups: list[dict] = []
    for prefix in sorted(by_prefix):
        vols = sorted(by_prefix[prefix], key=lambda item: item["file"])
        labels = sorted({int(lbl) for v in vols for lbl in v.get("labels_present", []) if int(lbl) in CLASS_IDS})
        total_slices = sum(int(v.get("axial_slices", 0)) for v in vols)
        class_slices = {
            str(cid): sum(int(v.get("class_slices", {}).get(str(cid), 0)) for v in vols)
            for cid in CLASS_IDS
        }
        groups.append(
            {
                "prefix": prefix,
                "volumes": [v["file"] for v in vols],
                "labels": labels,
                "axial_slices": total_slices,
                "class_slices": class_slices,
            }
        )
    return groups, sorted(excluded)


def _stratified_bucket_assign(
    groups: list[dict],
    target_ratios: dict[str, float],
    seed: int,
) -> dict[str, list[dict]]:
    """Rarity-first multi-label stratified group assignment."""
    rng = random.Random(seed)
    bucket_names = list(target_ratios.keys())
    total_groups = len(groups)
    target_counts = {b: total_groups * r for b, r in target_ratios.items()}

    # Global label frequencies across groups
    label_freq = {cid: sum(1 for g in groups if cid in g["labels"]) for cid in CLASS_IDS}
    label_targets = {
        b: {cid: label_freq[cid] * r for cid in CLASS_IDS} for b, r in target_ratios.items()
    }

    buckets: dict[str, list[dict]] = {b: [] for b in bucket_names}
    bucket_label_counts: dict[str, dict[int, int]] = {
        b: {cid: 0 for cid in CLASS_IDS} for b in bucket_names
    }

    # Shuffle then sort by rarest label present (rarest classes assigned first for maximal balance)
    ordered = list(groups)
    rng.shuffle(ordered)
    ordered.sort(
        key=lambda g: (
            min((label_freq[c] for c in g["labels"]), default=9999),
            -len(g["labels"]),
            -g["axial_slices"],
        )
    )

    for grp in ordered:
        best_bucket = None
        best_score = -1e18
        for b in bucket_names:
            # Deficit score prioritizes rare labels + respecting bucket capacity
            size_deficit = (target_counts[b] - len(buckets[b])) / max(1.0, target_counts[b])
            label_deficit = 0.0
            for c in grp["labels"]:
                rarity_weight = total_groups / max(1.0, float(label_freq[c]))
                c_target = max(0.5, label_targets[b][c])
                label_deficit += rarity_weight * (c_target - bucket_label_counts[b][c]) / c_target
            score = label_deficit + 2.5 * size_deficit + rng.uniform(-1e-6, 1e-6)
            if score > best_score:
                best_score = score
                best_bucket = b
        assert best_bucket is not None
        buckets[best_bucket].append(grp)
        for c in grp["labels"]:
            bucket_label_counts[best_bucket][c] += 1

    return buckets


def _summarize_bucket(grps: list[dict]) -> dict:
    vols = sorted(v for g in grps for v in g["volumes"])
    return {
        "group_count": len(grps),
        "volume_count": len(vols),
        "axial_slices": sum(g["axial_slices"] for g in grps),
        "volumes_per_class": {
            str(cid): sum(1 for g in grps if cid in g["labels"]) for cid in CLASS_IDS
        },
        "slices_per_class": {
            str(cid): sum(g["class_slices"][str(cid)] for g in grps) for cid in CLASS_IDS
        },
    }


def build_split(seed: int = 20261028) -> dict:
    inventory = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))
    groups, excluded = _group_volumes(inventory)

    # 1. Locked 5-Fold Stratified Patient-Prefix CV (research track)
    fold_ratios = {f"fold_{i}": 0.2 for i in range(5)}
    fold_buckets = _stratified_bucket_assign(groups, fold_ratios, seed=seed)

    folds: dict[str, list[str]] = {}
    fold_prefixes: dict[str, list[str]] = {}
    fold_summaries: dict[str, dict] = {}
    for fold_name, grps in fold_buckets.items():
        folds[fold_name] = sorted(v for g in grps for v in g["volumes"])
        fold_prefixes[fold_name] = sorted(g["prefix"] for g in grps)
        fold_summaries[fold_name] = _summarize_bucket(grps)

    # Verify zero overlap across all 5 folds at both prefix and volume levels
    seen_prefixes: set[str] = set()
    seen_volumes: set[str] = set()
    for fname in folds:
        ps = set(fold_prefixes[fname])
        vs = set(folds[fname])
        assert seen_prefixes.isdisjoint(ps), f"Prefix overlap in {fname}"
        assert seen_volumes.isdisjoint(vs), f"Volume overlap in {fname}"
        seen_prefixes |= ps
        seen_volumes |= vs
    assert len(seen_volumes) == 188, f"Expected 188 clean volumes, got {len(seen_volumes)}"

    # 2. Locked 70/15/15 Holdout Split (for Plan A baseline & model-service checkpointing)
    holdout_ratios = {"train": 0.70, "val": 0.15, "test": 0.15}
    holdout_buckets = _stratified_bucket_assign(groups, holdout_ratios, seed=seed + 7)
    holdout_splits: dict[str, list[str]] = {}
    holdout_prefixes: dict[str, list[str]] = {}
    holdout_summary: dict[str, dict] = {}
    for split_name, grps in holdout_buckets.items():
        holdout_splits[split_name] = sorted(v for g in grps for v in g["volumes"])
        holdout_prefixes[split_name] = sorted(g["prefix"] for g in grps)
        holdout_summary[split_name] = _summarize_bucket(grps)

    assert set(holdout_prefixes["train"]).isdisjoint(holdout_prefixes["val"])
    assert set(holdout_prefixes["train"]).isdisjoint(holdout_prefixes["test"])
    assert set(holdout_prefixes["val"]).isdisjoint(holdout_prefixes["test"])
    assert sum(len(v) for v in holdout_splits.values()) == 188

    # Volume -> metadata map for fast lookup in scripts and notebooks
    vol_to_meta = {
        entry["file"]: {
            "prefix": entry["candidate_group_prefix"],
            "image_member": entry["image_path"],
            "mask_member": entry["mask_path"],
            "axial_slices": entry["axial_slices"],
            "labels_present": entry["labels_present"],
        }
        for entry in inventory
        if entry.get("image_mask_geometry_matches", False)
    }

    payload = {
        "schema_version": "bhsd-patient-prefix-split-v1",
        "dataset": "BHSD (label_192)",
        "seed": seed,
        "grouped_by": "candidate_group_prefix",
        "repeated_prefix_kept_together": ["ID_2db7ee14"],
        "excluded_geometry_mismatch_volumes": excluded,
        "clean_volume_count": 188,
        "unique_group_count": len(groups),
        "overlap_verified_zero": True,
        "class_names": CLASS_NAMES,
        "holdout": {
            "ratios": holdout_ratios,
            "summary": holdout_summary,
            "splits": holdout_splits,
            "prefixes": holdout_prefixes,
        },
        "cv_5fold": {
            "num_folds": 5,
            "summary": fold_summaries,
            "folds": folds,
            "prefixes": fold_prefixes,
        },
        "volume_metadata": vol_to_meta,
    }
    canonical = json.dumps(
        {"holdout": holdout_splits, "cv_5fold": folds, "excluded": excluded},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    payload["sha256"] = hashlib.sha256(canonical).hexdigest()
    return payload


def main() -> None:
    doc = build_split()
    OUT_PATH.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} (SHA-256: {doc['sha256']})")
    print("\nHoldout 70/15/15 summary:")
    for k, s in doc["holdout"]["summary"].items():
        print(f"  {k:5s}: {s['volume_count']:3d} vols ({s['group_count']:3d} groups), class_vols={s['volumes_per_class']}")
    print("\n5-Fold CV summary:")
    for k, s in doc["cv_5fold"]["summary"].items():
        print(f"  {k}: {s['volume_count']:3d} vols ({s['group_count']:3d} groups), class_vols={s['volumes_per_class']}")


if __name__ == "__main__":
    main()
