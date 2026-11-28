import pytest

from core.backup_engine import BackupEngine


@pytest.fixture
def engine(tmp_path):
    return BackupEngine(tmp_path / "backups")


@pytest.fixture
def collection():
    return {
        "device_id": "router-01",
        "status": "success",
        "results": {
            "configuration": {
                "command": "show running-config",
                "output": "hostname ROUTER-01\ninterface eth0\n",
                "error": "",
                "exit_code": 0
            }
        }
    }


def test_create_backup(engine, collection):
    manifest = engine.create_backup("router-01", collection)

    assert manifest["status"] == "completed"
    assert manifest["sha256"]
    assert manifest["size_bytes"] > 0


def test_list_backups(engine, collection):
    engine.create_backup("router-01", collection)

    backups = engine.list_backups("router-01")

    assert len(backups) == 1
    assert backups[0]["device_id"] == "router-01"


def test_verify_backup(engine, collection):
    manifest = engine.create_backup("router-01", collection)

    result = engine.verify_backup(
        "router-01",
        manifest["backup_id"]
    )

    assert result["valid"] is True


def test_empty_configuration_rejected(engine, collection):
    collection["results"]["configuration"]["output"] = ""

    with pytest.raises(ValueError):
        engine.create_backup("router-01", collection)


def test_failed_collection_rejected(engine, collection):
    collection["status"] = "failed"

    with pytest.raises(ValueError):
        engine.create_backup("router-01", collection)


def test_tampered_backup_detected(engine, collection):
    manifest = engine.create_backup("router-01", collection)

    config_path = (
        engine.backup_dir
        / "router-01"
        / manifest["backup_id"]
        / "configuration.txt"
    )

    config_path.write_text("modified configuration", encoding="utf-8")

    result = engine.verify_backup(
        "router-01",
        manifest["backup_id"]
    )

    assert result["valid"] is False


def test_invalid_device_id_rejected(engine, collection):
    with pytest.raises(ValueError):
        engine.create_backup("../outside", collection)
