"""Tests for the 5-Agent Collaborative Neuro-Symbolic Engine (MRI Ischemic + CT Hemorrhagic)."""

from __future__ import annotations


def test_multi_agent_mri_review_endpoint(signed):
    studies = signed.get("/api/v1/studies").json()
    assert studies, "Expected demo study in test DB"
    study_id = studies[0]["id"]

    res = signed.post(
        f"/api/v1/studies/{study_id}/multi-agent-review",
        json={
            "age_years": 68,
            "systolic_bp": 192,
            "diastolic_bp": 110,
            "anticoagulant_use": True,
            "dysphagia_risk": True,
            "symptom_onset_hours": 3.0,
            "recent_tia_or_stroke_1m": True,
            "stroke_etiology": "large_artery_atherosclerosis",
            "mean_mc_variance": 0.08,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["modality_track"] == "MRI_3D_ISCHEMIC"
    assert body["research_use_only"] is True
    assert len(body["agents"]) == 5
    # Elevated MC variance should escalate review gate
    assert body["review_gate"] == "mandatory_specialist_escalation"
    rule_ids = {r["rule_id"] for r in body["symbolic_rules"]}
    assert "CLIN-BP-CRISIS" in rule_ids
    assert "CLIN-ANTICOAG-ISCH" in rule_ids
    assert "CLIN-WINDOW-HYPERACUTE" in rule_ids
    assert "CLIN-DYSPHAGIA-SAFETY" in rule_ids
    assert body["rre90"]["score"] >= 3


def test_multi_agent_ct_analysis_with_disagreement_and_ich_rules(signed):
    precomputed = {
        "contract_version": "1.0",
        "study_id": "ct-bhsd-test-01",
        "input_sha256": "a" * 64,
        "slice_index": 18,
        "volume_shape": [512, 512, 32],
        "weights_sha256": "b" * 64,
        "arch_mode": "hybrid_moe_guided",
        "task_mode": "multilabel_full",
        "temperature_T": 1.12,
        "predicted_class": "epidural",
        "predicted_class_ar": "نزف فوق الجافية (EDH)",
        "detected_subtypes": ["epidural", "intraventricular"],
        "any_hemorrhage_probability": 0.91,
        "probabilities": {
            "epidural": 0.91,
            "intraparenchymal": 0.14,
            "intraventricular": 0.72,
            "subarachnoid": 0.11,
            "subdural": 0.08,
        },
        "agents": {
            "cnn_specialist_probs": {
                "epidural": 0.94,
                "intraparenchymal": 0.10,
                "intraventricular": 0.75,
                "subarachnoid": 0.09,
                "subdural": 0.05,
            },
            "vit_specialist_probs": {
                "epidural": 0.42,
                "intraparenchymal": 0.18,
                "intraventricular": 0.65,
                "subarachnoid": 0.15,
                "subdural": 0.78,
            },
            "moe_gate_weights": {"cnn": 0.63, "vit": 0.37},
            "disagreement_js": 0.31,
            "agreement_status": "conflict_review_required",
        },
        "gradcam": {
            "method": "Multi-Branch MoE-Weighted Grad-CAM (CNN + ViT)",
            "target_class": "epidural",
            "peak_xy_norm": [0.72, 0.41],
            "attention_area_ge_05": 0.09,
            "hemisphere_bias": "right_image_side",
            "overlay_png_base64": "iVBORw0KGgo=",
        },
    }

    res = signed.post(
        "/api/v1/multi-agent/analyze-ct",
        json={
            "age_years": 71,
            "systolic_bp": 185,
            "diastolic_bp": 105,
            "anticoagulant_use": True,
            "precomputed_ct_prediction": precomputed,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["modality_track"] == "CT_HEMORRHAGIC"
    assert body["research_use_only"] is True
    assert len(body["agents"]) == 5
    # High CNN vs ViT disagreement MUST escalate!
    assert body["review_gate"] == "mandatory_specialist_escalation"
    assert body["agents"][3]["status"] == "escalated"

    rule_ids = {r["rule_id"] for r in body["symbolic_rules"]}
    assert {
        "ICH-EDH-01",
        "ICH-IVH-01",
        "ICH-MULTI-COMPARTMENT",
        "CLIN-BP-CRISIS",
        "CLIN-ANTICOAG-ICH",
        "CLIN-AGE-ELDERLY-ICH",
    } <= rule_ids
    snomed_codes = {c["code"] for c in body["ontology_concepts"] if c["ontology"] == "SNOMED-CT"}
    assert {"444061001", "230709007", "706882009"} <= snomed_codes


def test_research_benchmarks_endpoint(signed):
    res = signed.get("/api/v1/multi-agent/research-benchmarks")
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["research_use_only"] is True
    assert len(data["bhsd_samples"]) == 5
    assert "model_service_health" in data
