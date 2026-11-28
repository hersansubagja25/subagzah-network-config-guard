import difflib

from core.backup_engine import BackupEngine


class DiffEngine:
    def __init__(self, backup_engine=None):
        self.backup_engine = backup_engine or BackupEngine()

    def compare(self, device_id, old_backup_id, new_backup_id):
        if old_backup_id == new_backup_id:
            raise ValueError("Cannot compare a backup with itself")

        old_check = self.backup_engine.verify_backup(
            device_id, old_backup_id
        )
        new_check = self.backup_engine.verify_backup(
            device_id, new_backup_id
        )

        if not old_check["valid"]:
            raise ValueError("Old backup failed checksum verification")

        if not new_check["valid"]:
            raise ValueError("New backup failed checksum verification")

        old_path = (
            self.backup_engine.backup_dir
            / device_id / old_backup_id / "configuration.txt"
        )
        new_path = (
            self.backup_engine.backup_dir
            / device_id / new_backup_id / "configuration.txt"
        )

        old_lines = old_path.read_text(encoding="utf-8").splitlines()
        new_lines = new_path.read_text(encoding="utf-8").splitlines()

        matcher = difflib.SequenceMatcher(
            a=old_lines,
            b=new_lines,
            autojunk=False
        )

        added = []
        removed = []
        changed = []

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            before = old_lines[i1:i2]
            after = new_lines[j1:j2]

            if tag == "insert":
                added.extend(after)

            elif tag == "delete":
                removed.extend(before)

            elif tag == "replace":
                changed.append({
                    "before": before,
                    "after": after
                })

        diff_lines = list(difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"backup/{old_backup_id}",
            tofile=f"backup/{new_backup_id}",
            lineterm=""
        ))

        return {
            "device_id": device_id,
            "old_backup_id": old_backup_id,
            "new_backup_id": new_backup_id,
            "summary": {
                "added": len(added),
                "removed": len(removed),
                "changed": len(changed)
            },
            "added": added,
            "removed": removed,
            "changed": changed,
            "unified_diff": diff_lines
        }
