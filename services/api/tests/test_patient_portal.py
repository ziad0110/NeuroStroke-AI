"""Tests for the Patient Companion API endpoints (BE-FAST, safety-gated guidance, and simplified study overview)."""

from __future__ import annotations


def test_befast_emergency_and_clear_states_public(client):
    # BE-FAST must be accessible without sign-in during acute emergencies.
    clear = client.post(
        "/api/v1/patient/befast",
        json={
            "balance_loss": False,
            "eye_vision_change": False,
            "face_drooping": False,
            "arm_weakness": False,
            "speech_difficulty": False,
        },
    )
    assert clear.status_code == 200
    clear_data = clear.json()
    assert clear_data["emergency_alert"] is False
    assert clear_data["triggered_count"] == 0
    assert clear_data["urgency_level"] == "NO_ACUTE_BEFAST_SELECTED"
    assert clear_data["research_and_education_disclaimer"] is True

    urgent = client.post(
        "/api/v1/patient/befast",
        json={
            "face_drooping": True,
            "speech_difficulty": True,
            "onset_time_note": "10:15 AM",
        },
    )
    assert urgent.status_code == 200
    urgent_data = urgent.json()
    assert urgent_data["emergency_alert"] is True
    assert urgent_data["triggered_count"] == 2
    assert urgent_data["urgency_level"] == "CALL_EMERGENCY_NOW"
    assert urgent_data["onset_time_note"] == "10:15 AM"
    triggered_keys = {item["key"] for item in urgent_data["triggered_symptoms"]}
    assert triggered_keys == {"face_drooping", "speech_difficulty"}


def test_wellness_guidance_enforces_safety_gates(client):
    res = client.post(
        "/api/v1/patient/guidance",
        json={
            "has_dysphagia": True,
            "takes_warfarin": True,
            "has_balance_impairment": True,
            "has_diabetes": True,
            "has_hypertension": True,
            "mobility_level": "seated_only",
        },
    )
    assert res.status_code == 200
    body = res.json()

    alert_codes = {a["code"] for a in body["safety_alerts"]}
    assert {"SAFE-DYSPHAGIA", "SAFE-WARFARIN", "SAFE-FALL", "SAFE-DIABETES"} <= alert_codes

    # Seated-only / balance risk MUST NOT recommend walking exercises.
    exercise_levels = {ex["level"] for ex in body["exercise_plan"]}
    assert "walking" not in exercise_levels
    assert "seated" in exercise_levels

    # Explicit disclaimer must always be returned.
    assert "ليست وصفة طبية" in body["disclaimer_ar"]
    assert "NOT a medical prescription" in body["disclaimer_en"]

    # Independent low-risk profile includes walking guidance and no critical safety alerts.
    low_risk = client.post(
        "/api/v1/patient/guidance",
        json={
            "has_dysphagia": False,
            "takes_warfarin": False,
            "has_balance_impairment": False,
            "has_diabetes": False,
            "has_hypertension": False,
            "mobility_level": "independent",
        },
    )
    assert low_risk.status_code == 200
    low_body = low_risk.json()
    assert low_body["safety_alerts"] == []
    assert any(ex["level"] == "walking" for ex in low_body["exercise_plan"])


def test_patient_overview_requires_auth_and_summarizes_studies(client, signed):
    # Use a fresh unauthenticated client check by clearing cookies on a temporary request
    anon = client
    anon.cookies.clear()
    unauth = anon.get("/api/v1/patient/overview")
    assert unauth.status_code == 401

    # Re-authenticate with demo account and verify patient overview structure
    assert signed.post("/api/v1/auth/demo").status_code == 200
    ov = signed.get("/api/v1/patient/overview")
    assert ov.status_code == 200
    data = ov.json()
    assert data["research_use_only"] is True
    assert data["user_display_name"]
    assert len(data["studies"]) >= 1
    first = data["studies"][0]
    assert "plain_summary_ar" in first
    assert "plain_summary_en" in first
    assert "rre90" in first
    assert "date_prediction_scientific_note_ar" in first
    assert "disclaimer_ar" in data["default_guidance"]
