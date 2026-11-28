import pytest

from core.backup_engine import BackupEngine
from core.diff_engine import DiffEngine


@pytest.fixture
def engine(tmp_path):
    backup = BackupEngine(tmp_path / "backups")
    return backup, DiffEngine(backup)


def create_backup(backup_engine, content):
    result = {
        "status": "success",
        "results": {
            "configuration": {
                "output": content,
                "exit_code": 0
            }
        }
    }
    return backup_engine.create_backup("router-01", result)


def test_detect_added_lines(engine):
    backup, diff = engine

    old = create_backup(backup, "hostname R1\n")
    new = create_backup(backup, "hostname R1\ninterface eth0\n")

    result = diff.compare(
        "router-01", old["backup_id"], new["backup_id"]
    )

    assert result["summary"]["added"] == 1
    assert "interface eth0" in result["added"]


def test_detect_removed_lines(engine):
    backup, diff = engine

    old = create_backup(backup, "hostname R1\ninterface eth0\n")
    new = create_backup(backup, "hostname R1\n")

    result = diff.compare(
        "router-01", old["backup_id"], new["backup_id"]
    )

    assert result["summary"]["removed"] == 1
    assert "interface eth0" in result["removed"]


def test_detect_changed_block(engine):
    backup, diff = engine

    old = create_backup(backup, "hostname R1\nip address 10.0.0.1\n")
    new = create_backup(backup, "hostname R1\nip address 10.0.0.2\n")

    result = diff.compare(
        "router-01", old["backup_id"], new["backup_id"]
    )

    assert result["summary"]["changed"] == 1
    assert result["changed"][0]["before"] == ["ip address 10.0.0.1"]
    assert result["changed"][0]["after"] == ["ip address 10.0.0.2"]


def test_identical_backups(engine):
    backup, diff = engine

    old = create_backup(backup, "hostname R1\n")
    new = create_backup(backup, "hostname R1\n")

    result = diff.compare(
        "router-01", old["backup_id"], new["backup_id"]
    )

    assert result["summary"] == {
        "added": 0, "removed": 0, "changed": 0
    }


def test_same_backup_rejected(engine):
    backup, diff = engine
    item = create_backup(backup, "hostname R1\n")

    with pytest.raises(ValueError):
        diff.compare(
            "router-01", item["backup_id"], item["backup_id"]
        )


def test_tampered_backup_rejected(engine):
    backup, diff = engine

    old = create_backup(backup, "hostname R1\n")
    new = create_backup(backup, "hostname R2\n")

    config = (
        backup.backup_dir / "router-01"
        / old["backup_id"] / "configuration.txt"
    )
    config.write_text("tampered\n", encoding="utf-8")

    with pytest.raises(ValueError):
        diff.compare(
            "router-01", old["backup_id"], new["backup_id"]
        )
