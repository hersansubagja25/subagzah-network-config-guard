import hashlib
import json
import re
import os
import tempfile

from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
BACKUP_DIR = BASE_DIR / "storage" / "backups"


class BackupEngine:
    def __init__(self, backup_dir=BACKUP_DIR):
        self.backup_dir = Path(backup_dir).resolve()
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.backup_dir, 0o700)

    @staticmethod
    def _safe_device_id(device_id):
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", str(device_id)):
            raise ValueError("Invalid device ID")
        return device_id

    @staticmethod
    def _sha256(content):
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def create_backup(self, device_id, collection_result):
        device_id = self._safe_device_id(device_id)

        if collection_result.get("status") != "success":
            raise ValueError("Cannot backup unsuccessful collection")

        results = collection_result.get("results", {})
        configuration = results.get("configuration", {})

        if configuration.get("exit_code") != 0:
            raise ValueError("Configuration command failed")

        content = configuration.get("output", "")

        if not isinstance(content, str) or not content.strip():
            raise ValueError("Configuration output is empty")

        checksum = self._sha256(content)
        timestamp = datetime.now(timezone.utc)
        backup_id = timestamp.strftime("%Y%m%dT%H%M%S%fZ")

        device_dir = self.backup_dir / device_id
        device_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(device_dir, 0o700)

        backup_dir = device_dir / backup_id
        backup_dir.mkdir(exist_ok=False, mode=0o700)
        os.chmod(backup_dir, 0o700)

        config_path = backup_dir / "configuration.txt"
        manifest_path = backup_dir / "manifest.json"

        manifest = {
            "backup_id": backup_id,
            "device_id": device_id,
            "created_at": timestamp.isoformat(),
            "sha256": checksum,
            "size_bytes": len(content.encode("utf-8")),
            "configuration_file": "configuration.txt",
            "status": "completed"
        }

        try:
            self._atomic_write(config_path, content)
            self._atomic_write(
                manifest_path,
                json.dumps(manifest, indent=4)
            )
        except Exception:
            # Do not leave an incomplete backup marked as valid.
            for path in (config_path, manifest_path):
                path.unlink(missing_ok=True)
            backup_dir.rmdir()
            raise

        return manifest

    @staticmethod
    def _atomic_write(path, content):
        temp_path = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                delete=False
            ) as temp_file:
                temp_path = Path(temp_file.name)
                os.chmod(temp_path, 0o600)
                temp_file.write(content)
                temp_file.flush()
                os.fsync(temp_file.fileno())

            os.replace(temp_path, path)

        finally:
            if temp_path and temp_path.exists():
                temp_path.unlink()

    def list_backups(self, device_id=None):
        records = []

        if device_id is not None:
            self._safe_device_id(device_id)
            search_dirs = [self.backup_dir / device_id]
        else:
            search_dirs = list(self.backup_dir.iterdir())

        for device_dir in search_dirs:
            if not device_dir.is_dir():
                continue

            for manifest_path in device_dir.glob("*/manifest.json"):
                try:
                    with manifest_path.open(
                        "r", encoding="utf-8"
                    ) as file:
                        records.append(json.load(file))
                except (OSError, json.JSONDecodeError):
                    continue

        return sorted(
            records,
            key=lambda item: item.get("created_at", ""),
            reverse=True
        )

    def verify_backup(self, device_id, backup_id):
        device_id = self._safe_device_id(device_id)

        if not re.fullmatch(r"[0-9TZ]+", str(backup_id)):
            raise ValueError("Invalid backup ID")

        backup_dir = self.backup_dir / device_id / backup_id
        config_path = backup_dir / "configuration.txt"
        manifest_path = backup_dir / "manifest.json"

        if not config_path.is_file() or not manifest_path.is_file():
            return {"valid": False, "reason": "Backup files missing"}

        try:
            manifest = json.loads(
                manifest_path.read_text(encoding="utf-8")
            )
            content = config_path.read_text(encoding="utf-8")
        except (OSError, json.JSONDecodeError):
            return {"valid": False, "reason": "Backup unreadable"}

        actual_hash = self._sha256(content)
        valid = actual_hash == manifest.get("sha256")

        return {
            "valid": valid,
            "expected_sha256": manifest.get("sha256"),
            "actual_sha256": actual_hash,
            "reason": "Checksum match" if valid else "Checksum mismatch"
        }
