import json

import app as application


def test_ssh_collection_success(tmp_path, monkeypatch):
    device = {
        "id": "lab-router",
        "name": "LAB ROUTER",
        "host": "192.0.2.10",
        "username": "lab",
        "device_type": "frr",
        "enabled": True,
    }

    config = "hostname LAB-ROUTER\ninterface lo\n"

    monkeypatch.setattr(
        application.manager,
        "get_device",
        lambda device_id: device if device_id == "lab-router" else None
    )

    def fake_collect(device_arg, password=None, key_filename=None):
        assert password == "temporary-secret"
        return {
            "device_id": "lab-router",
            "status": "success",
            "results": {
                "version": {"exit_code": 0, "output": "FRR"},
                "interfaces": {"exit_code": 0, "output": "lo"},
                "configuration": {
                    "exit_code": 0,
                    "output": config
                }
            }
        }

    monkeypatch.setattr(
        application.ssh_collector,
        "collect",
        fake_collect
    )

    monkeypatch.setattr(
        application.backup_engine,
        "create_backup",
        lambda device_id, collection: {
            "backup_id": "20261128T100000000000Z",
            "created_at": "2026-11-28T10:00:00+00:00",
            "sha256": "test-checksum",
            "size_bytes": len(config.encode()),
        }
    )

    monkeypatch.setattr(
        application.backup_engine,
        "verify_backup",
        lambda device_id, backup_id: {"valid": True}
    )

    monkeypatch.setattr(
        application,
        "REPORT_DIR",
        tmp_path
    )

    test_client = application.app.test_client()
    response = test_client.post(
        "/api/devices/lab-router/collect",
        json={"password": "temporary-secret"}
    )

    assert response.status_code == 201

    result = response.get_json()
    assert result["status"] == "success"
    assert result["backup"]["verified"] is True
    assert "audit" in result

    # Raw configuration and password must not be returned.
    response_text = response.get_data(as_text=True)
    assert config not in response_text
    assert "temporary-secret" not in response_text

    # Password must not be stored in the audit report.
    report = json.loads(
        (tmp_path / "lab-router.json").read_text()
    )
    assert "temporary-secret" not in json.dumps(report)


def test_ssh_collection_failed(monkeypatch):
    device = {
        "id": "lab-router",
        "name": "LAB ROUTER",
        "host": "192.0.2.10",
        "username": "lab",
        "device_type": "frr",
        "enabled": True,
    }

    monkeypatch.setattr(
        application.manager,
        "get_device",
        lambda device_id: device
    )

    monkeypatch.setattr(
        application.ssh_collector,
        "collect",
        lambda *args, **kwargs: {
            "device_id": "lab-router",
            "status": "failed",
            "error": "SSH collection failed: AuthenticationException"
        }
    )

    test_client = application.app.test_client()
    response = test_client.post(
        "/api/devices/lab-router/collect",
        json={"password": "wrong-password"}
    )

    assert response.status_code == 502
    assert response.get_json()["status"] == "failed"


def test_ssh_collection_unknown_device(monkeypatch):
    monkeypatch.setattr(
        application.manager,
        "get_device",
        lambda device_id: None
    )

    test_client = application.app.test_client()
    response = test_client.post(
        "/api/devices/unknown-router/collect",
        json={"password": "temporary-secret"}
    )

    assert response.status_code == 404
