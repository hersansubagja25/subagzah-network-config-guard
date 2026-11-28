import json
import re
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DEVICE_FILE = BASE_DIR / "config" / "devices.json"


class DeviceManager:
    ALLOWED_TYPES = {"frr", "mikrotik", "cisco", "huawei", "generic", "linux"}

    def __init__(self, path=DEVICE_FILE):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

        if not self.path.exists():
            self.save([])

    def load(self):
        with self.path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        return data.get("devices", [])

    def save(self, devices):
        with self.path.open("w", encoding="utf-8") as file:
            json.dump({"devices": devices}, file, indent=4)

    def add_device(self, device):
        required = ("id", "name", "host", "username", "device_type")

        for field in required:
            if not device.get(field):
                raise ValueError(f"Missing required field: {field}")

        if not re.fullmatch(r"[a-zA-Z0-9_-]+", device["id"]):
            raise ValueError("Device ID may only contain letters, numbers, _ and -")

        if device["device_type"] not in self.ALLOWED_TYPES:
            raise ValueError("Unsupported device type")

        port = int(device.get("port", 22))
        if not 1 <= port <= 65535:
            raise ValueError("Invalid SSH port")

        devices = self.load()

        if any(item["id"] == device["id"] for item in devices):
            raise ValueError("Device ID already exists")

        record = {
            "id": device["id"],
            "name": device["name"],
            "host": device["host"],
            "port": port,
            "username": device["username"],
            "device_type": device["device_type"],
            "enabled": bool(device.get("enabled", True)),
            "description": device.get("description", "")
        }

        devices.append(record)
        self.save(devices)
        return record

    def get_device(self, device_id):
        return next(
            (device for device in self.load()
             if device["id"] == device_id),
            None
        )

    def delete_device(self, device_id):
        devices = self.load()
        updated = [item for item in devices if item["id"] != device_id]

        if len(updated) == len(devices):
            return False

        self.save(updated)
        return True
