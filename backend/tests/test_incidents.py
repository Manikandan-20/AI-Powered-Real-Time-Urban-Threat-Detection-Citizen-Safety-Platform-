"""Tests for incidents, citizen emergency/SOS reports, alerts, and analytics."""


def test_incident_lifecycle_and_filtering(client, operator_headers, admin_headers, citizen_headers):
    # Citizen cannot directly create CCTV incidents
    forbidden = client.post(
        "/api/incidents/",
        headers=citizen_headers,
        json={
            "incident_type": "FIRE",
            "severity": "CRITICAL",
            "description": "Unauthorized creation test",
        },
    )
    assert forbidden.status_code == 403

    # Operator creates incidents
    create_1 = client.post(
        "/api/incidents/",
        headers=operator_headers,
        json={
            "incident_type": "FIRE",
            "severity": "CRITICAL",
            "confidence_score": 0.92,
            "description": "Smoke and flame detected near market square.",
        },
    )
    assert create_1.status_code == 201
    inc_id = create_1.json()["id"]

    create_2 = client.post(
        "/api/incidents/",
        headers=operator_headers,
        json={
            "incident_type": "HIGH_CROWD_DENSITY",
            "severity": "MEDIUM",
            "description": "Moderate crowd buildup at transit station.",
        },
    )
    assert create_2.status_code == 201

    # Filter by type & severity
    filtered = client.get(
        "/api/incidents/?incident_type=FIRE&severity=CRITICAL",
        headers=operator_headers,
    )
    assert filtered.status_code == 200
    items = filtered.json()
    assert len(items) == 1
    assert items[0]["id"] == inc_id

    # Get by ID
    detail = client.get(f"/api/incidents/{inc_id}", headers=operator_headers)
    assert detail.status_code == 200
    assert detail.json()["status"] == "OPEN"

    # Update status
    status_resp = client.patch(
        f"/api/incidents/{inc_id}/status",
        headers=operator_headers,
        json={"status": "RESOLVED"},
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "RESOLVED"

    # Operator cannot delete; Admin can delete
    op_del = client.delete(f"/api/incidents/{inc_id}", headers=operator_headers)
    assert op_del.status_code == 403

    adm_del = client.delete(f"/api/incidents/{inc_id}", headers=admin_headers)
    assert adm_del.status_code == 204


def test_emergency_report_and_sos_submission(client, citizen_headers, admin_headers):
    # Coordinates without consent must be rejected
    bad_consent = client.post(
        "/api/emergency/report",
        headers=citizen_headers,
        json={
            "category": "Accident",
            "description": "Two-car collision blocking main avenue.",
            "location_consent": False,
            "latitude": 33.6844,
            "longitude": 73.0479,
        },
    )
    assert bad_consent.status_code == 422

    # Valid emergency report with manual address
    report_resp = client.post(
        "/api/emergency/report",
        headers=citizen_headers,
        json={
            "category": "Fire",
            "description": "Electrical transformer sparking outside block C.",
            "location_consent": False,
            "manual_address": "Block C, Main Civic Center",
        },
    )
    assert report_resp.status_code == 201
    report_data = report_resp.json()
    assert report_data["category"] == "Fire"
    assert report_data["latitude"] is None
    assert "administrator dashboard" in report_data["prototype_notice"].lower()

    # Valid SOS request with consented GPS
    sos_resp = client.post(
        "/api/emergency/sos",
        headers=citizen_headers,
        json={
            "category": "Personal safety",
            "description": "Need immediate assistance at pedestrian underpass.",
            "location_consent": True,
            "latitude": 33.6844,
            "longitude": 73.0479,
        },
    )
    assert sos_resp.status_code == 201
    assert sos_resp.json()["is_sos"] is True

    # Citizen can view own reports
    my_reports = client.get("/api/emergency/my-reports", headers=citizen_headers)
    assert my_reports.status_code == 200
    assert len(my_reports.json()) == 2

    # Admin sees generated alerts and analytics
    alerts_resp = client.get("/api/alerts/", headers=admin_headers)
    assert alerts_resp.status_code == 200
    assert len(alerts_resp.json()) == 2

    analytics_resp = client.get("/api/analytics/dashboard", headers=admin_headers)
    assert analytics_resp.status_code == 200
    dash = analytics_resp.json()
    assert dash["summary"]["total_emergency_reports"] == 2
    assert dash["summary"]["total_alerts"] == 2
