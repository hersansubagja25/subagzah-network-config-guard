import pytest
from core.device_manager import DeviceManager


@pytest.fixture
def manager(tmp_path):
    return DeviceManager(tmp_path / "devices.json")


def sample_device():
    return {
        "id": "router-01",
        "name": "Lab Router 01",
        "host": "192.0.2.10",
        "port": 22,
        "username": "admin",
        "device_type": "frr"
    }


def test_add_device(manager):
    device = manager.add_device(sample_device())

    assert device["id"] == "router-01"
    assert len(manager.load()) == 1


def test_duplicate_device_rejected(manager):
    manager.add_device(sample_device())

    with pytest.raises(ValueError):
        manager.add_device(sample_device())


def test_invalid_device_type_rejected(manager):
    device = sample_device()
    device["device_type"] = "unknown"

    with pytest.raises(ValueError):
        manager.add_device(device)


def test_delete_device(manager):
    manager.add_device(sample_device())

    assert manager.delete_device("router-01") is True
    assert manager.load() == []


def test_password_is_not_saved(manager):
    device = sample_device()
    device["password"] = "do-not-save"

    manager.add_device(device)

    saved = manager.path.read_text(encoding="utf-8")
    assert "do-not-save" not in saved
