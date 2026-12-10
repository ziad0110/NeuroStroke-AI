"""Generate a deterministic, leak-free, lesion-size-stratified patient split for ISLES-2022.

Rules enforced (matching docs/dataset-assessment/ISLES2022_Supervisor_Requirements_AR.md):
1. Splitting happens strictly at the subject/patient level BEFORE any slicing or augmentation.
2. Exact target counts: 175 train / 25 val / 50 test (total 250 subjects).
3. Stratified across lesion voxel burden (empty masks + lesion-volume quartiles) with fixed seed.
4. Saves split_v1.json with deterministic SHA-256 manifest digest and zero-overlap assertion.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import random


SEED = 20261028
TARGET_COUNTS = {"train": 175, "val": 25, "test": 50}


def build_split(inventory_path: Path, output_path: Path) -> dict:
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    subjects = sorted(inventory.keys())
    if len(subjects) != 250:
        raise ValueError(f"Expected 250 ISLES-2022 subjects, found {len(subjects)}")

    # Group subjects into 5 strata: empty masks + 4 lesion-size quartiles
    empty = [s for s in subjects if inventory[s]["msk"]["nonzero_voxels"] == 0]
    nonzero = sorted(
        (s for s in subjects if inventory[s]["msk"]["nonzero_voxels"] > 0),
        key=lambda s: (inventory[s]["msk"]["nonzero_voxels"], s),
    )

    q_size = len(nonzero) // 4
    strata = {
        "empty": empty,
        "q1_small": nonzero[:q_size],
        "q2_medium_small": nonzero[q_size : 2 * q_size],
        "q3_medium_large": nonzero[2 * q_size : 3 * q_size],
        "q4_large": nonzero[3 * q_size :],
    }

    rng = random.Random(SEED)
    assignments: dict[str, str] = {}
    counts = {"train": 0, "val": 0, "test": 0}

    # Place empty masks explicitly: 1 train, 1 val, 1 test (all splits test empty-mask behavior)
    empty_shuffled = list(empty)
    rng.shuffle(empty_shuffled)
    for sid, split_name in zip(empty_shuffled, ("train", "val", "test"), strict=False):
        assignments[sid] = split_name
        counts[split_name] += 1

    # Distribute each nonzero quartile proportionally to remaining targets (70% train / 10% val / 20% test)
    remaining_stratum_keys = ["q1_small", "q2_medium_small", "q3_medium_large", "q4_large"]
    # Exact per-quartile allocations for val (24 left -> 6 each) and test (49 left -> 12,12,12,13)
    val_quotas = [6, 6, 6, 6]
    test_quotas = [12, 12, 12, 13]

    for key, v_q, t_q in zip(remaining_stratum_keys, val_quotas, test_quotas, strict=True):
        group = list(strata[key])
        rng.shuffle(group)
        for sid in group[:v_q]:
            assignments[sid] = "val"
            counts["val"] += 1
        for sid in group[v_q : v_q + t_q]:
            assignments[sid] = "test"
            counts["test"] += 1
        for sid in group[v_q + t_q :]:
            assignments[sid] = "train"
            counts["train"] += 1

    assert counts == TARGET_COUNTS, f"Split counts mismatch: {counts} != {TARGET_COUNTS}"
    assert len(assignments) == 250

    splits = {
        name: sorted(sid for sid, sp in assignments.items() if sp == name)
        for name in ("train", "val", "test")
    }
    # Strict zero-leakage verification
    assert set(splits["train"]).isdisjoint(splits["val"])
    assert set(splits["train"]).isdisjoint(splits["test"])
    assert set(splits["val"]).isdisjoint(splits["test"])

    summary = {}
    for name, sids in splits.items():
        vox = sorted(inventory[s]["msk"]["nonzero_voxels"] for s in sids)
        summary[name] = {
            "subject_count": len(sids),
            "empty_mask_count": sum(1 for x in vox if x == 0),
            "median_lesion_voxels": vox[len(vox) // 2],
            "min_lesion_voxels": vox[0],
            "max_lesion_voxels": vox[-1],
        }

    manifest_body = {
        "schema_version": "isles2022-patient-split-v1",
        "dataset": "ISLES-2022",
        "seed": SEED,
        "patient_level_only": True,
        "overlap_verified_zero": True,
        "counts": counts,
        "summary": summary,
        "splits": splits,
    }
    digest = hashlib.sha256(
        json.dumps(manifest_body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    result = {**manifest_body, "sha256": digest}

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parents[2]
    inv = repo_root / "docs" / "dataset-assessment" / "ISLES2022_subject_inventory.json"
    out = Path(__file__).resolve().parent / "split_v1.json"
    split = build_split(inv, out)
    print(f"Created {out} (SHA-256: {split['sha256']})")
    print(json.dumps(split["summary"], indent=2))
