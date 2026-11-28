import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from core.device_manager import DeviceManager
from core.backup_engine import BackupEngine
from core.diff_engine import DiffEngine
from core.audit_engine import AuditEngine
from collectors.ssh_collector import SSHCollector

app = Flask(__name__)

manager = DeviceManager()
backup_engine = BackupEngine()
diff_engine = DiffEngine(backup_engine)
audit_engine = AuditEngine()
ssh_collector = SSHCollector()

REPORT_DIR = Path("storage/reports")
REPORT_DIR.mkdir(parents=True, exist_ok=True)
os.chmod(REPORT_DIR, 0o700)


def report_path(device_id):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", device_id or ""):
        raise ValueError("Invalid device ID.")
    return REPORT_DIR / f"{device_id}.json"


@app.route("/")
def dashboard():
    return render_template("index.html")


@app.route("/api/health")
def health():
    return jsonify({
        "status": "online",
        "application": "SUBAGZAH NETWORK CONFIG GUARD"
    })


@app.route("/api/devices", methods=["GET"])
def devices():
    inventory = manager.load()
    return jsonify({
        "total": len(inventory),
        "devices": inventory
    })


@app.route("/api/devices", methods=["POST"])
def add_device():
    data = request.get_json(silent=True) or {}

    try:
        device = manager.add_device(data)
        return jsonify({
            "status": "created",
            "device": device
        }), 201
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/devices/<device_id>", methods=["DELETE"])
def delete_device(device_id):
    if manager.delete_device(device_id):
        return jsonify({"status": "deleted"})
    return jsonify({"error": "Device not found"}), 404


@app.route("/api/backups", methods=["GET"])
def backups():
    device_id = request.args.get("device_id")
    try:
        records = backup_engine.list_backups(device_id)
        return jsonify({"total": len(records), "backups": records})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/backups/<device_id>/<backup_id>/verify", methods=["GET"])
def verify_backup(device_id, backup_id):
    try:
        result = backup_engine.verify_backup(device_id, backup_id)
        return jsonify(result), 200 if result["valid"] else 409
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/backups/<device_id>/diff", methods=["GET"])
def compare_backups(device_id):
    old_id = request.args.get("old")
    new_id = request.args.get("new")

    if not old_id or not new_id:
        return jsonify({
            "error": "Both old and new backup IDs are required"
        }), 400

    try:
        result = diff_engine.compare(device_id, old_id, new_id)
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/audit", methods=["POST"])
def run_audit():
    data = request.get_json(silent=True) or {}
    device_id = data.get("device_id")
    config_text = data.get("config_text")

    if not device_id or not isinstance(config_text, str):
        return jsonify({
            "error": "device_id and config_text are required"
        }), 400

    device = next(
        (item for item in manager.load() if item.get("id") == device_id),
        None
    )

    if device is None:
        return jsonify({"error": "Device not found"}), 404

    try:
        result = audit_engine.audit(
            config_text,
            device_type=device.get("device_type", "generic")
        )
        result.update({
            "device_id": device_id,
            "device_name": device.get("name", device_id),
            "audited_at": datetime.now(timezone.utc).isoformat()
        })

        # Avoid persisting evidence that may expose credentials.
        for finding in result["findings"]:
            if finding["code"] in (
                "SNMP_DEFAULT_COMMUNITY",
                "PASSWORD_DIRECTIVE_FOUND"
            ):
                finding["evidence"] = "[REDACTED]"

        path = report_path(device_id)
        temp_path = path.with_suffix(".tmp")
        temp_path.write_text(
            json.dumps(result, indent=2),
            encoding="utf-8"
        )
        os.replace(temp_path, path)

        return jsonify(result), 201

    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/audit/<device_id>", methods=["GET"])
def get_audit(device_id):
    try:
        path = report_path(device_id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if not path.is_file():
        return jsonify({"error": "Audit report not found"}), 404

    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        return jsonify(report)
    except (OSError, json.JSONDecodeError):
        return jsonify({"error": "Unable to read audit report"}), 500


@app.route("/api/devices/<device_id>/collect", methods=["POST"])
def collect_device(device_id):
    device = manager.get_device(device_id)

    if device is None:
        return jsonify({"error": "Device not found"}), 404

    data = request.get_json(silent=True) or {}
    password = data.get("password")
    key_name = data.get("key_name")
    key_filename = None

    if password is not None and not isinstance(password, str):
        return jsonify({"error": "Invalid password format"}), 400

    if key_name is not None:
        if (
            not isinstance(key_name, str)
            or not re.fullmatch(r"[a-zA-Z0-9_.-]+", key_name)
            or key_name in (".", "..")
        ):
            return jsonify({"error": "Invalid SSH key name"}), 400

        if password is not None:
            return jsonify({
                "error": "Use either password or SSH key, not both"
            }), 400

        ssh_dir = (Path.home() / ".ssh").resolve()
        key_path = (ssh_dir / key_name).resolve()

        if key_path.parent != ssh_dir or not key_path.is_file():
            return jsonify({"error": "SSH key not found"}), 400

        if key_path.stat().st_mode & 0o077:
            return jsonify({
                "error": "SSH private key permissions must be 600 or stricter"
            }), 400

        key_filename = str(key_path)

    try:
        collection = ssh_collector.collect(
            device,
            password=password,
            key_filename=key_filename
        )

        if collection.get("status") != "success":
            return jsonify({
                "status": "failed",
                "error": collection.get("error", "SSH collection failed")
            }), 502

        # BackupEngine rejects unsuccessful configuration commands
        # and empty configuration output.
        manifest = backup_engine.create_backup(
            device_id,
            collection
        )

        verification = backup_engine.verify_backup(
            device_id,
            manifest["backup_id"]
        )

        if not verification["valid"]:
            return jsonify({
                "status": "error",
                "error": "Backup integrity verification failed"
            }), 500

        config_text = collection["results"]["configuration"]["output"]

        audit = audit_engine.audit(
            config_text,
            device_type=device.get("device_type", "generic")
        )

        audit.update({
            "device_id": device_id,
            "device_name": device.get("name", device_id),
            "audited_at": datetime.now(timezone.utc).isoformat()
        })

        # Redact potentially sensitive evidence before saving.
        for finding in audit["findings"]:
            if finding["code"] in (
                "SNMP_DEFAULT_COMMUNITY",
                "PASSWORD_DIRECTIVE_FOUND"
            ):
                finding["evidence"] = "[REDACTED]"

        path = report_path(device_id)
        temp_path = path.with_suffix(".tmp")
        temp_path.write_text(
            json.dumps(audit, indent=2),
            encoding="utf-8"
        )
        os.chmod(temp_path, 0o600)
        os.replace(temp_path, path)

        # Never return raw configuration output to the browser.
        return jsonify({
            "status": "success",
            "device_id": device_id,
            "backup": {
                "backup_id": manifest["backup_id"],
                "created_at": manifest["created_at"],
                "sha256": manifest["sha256"],
                "size_bytes": manifest["size_bytes"],
                "verified": verification["valid"]
            },
            "commands": {
                name: {
                    "exit_code": item["exit_code"]
                }
                for name, item in collection["results"].items()
            },
            "audit": audit
        }), 201

    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except (OSError, json.JSONDecodeError):
        return jsonify({"error": "Unable to save backup or audit report"}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)
