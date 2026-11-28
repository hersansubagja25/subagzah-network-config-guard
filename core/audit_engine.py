import re


class AuditEngine:
    """Read-only, text-based configuration audit."""

    def audit(self, config_text, device_type="generic"):
        if not isinstance(config_text, str) or not config_text.strip():
            raise ValueError("Configuration tidak boleh kosong.")

        text = config_text
        lowered = text.lower()
        findings = []

        def add(severity, code, message, evidence=None):
            findings.append({
                "severity": severity,
                "code": code,
                "message": message,
                "evidence": evidence,
            })

        # Hostname / system identity
        hostname_patterns = [
            r"(?im)^\s*hostname\s+\S+",
            r"(?im)^\s*sysname\s+\S+",
            r"(?im)^\s*/system\s+identity\s+set\s+.*name\s*=",
        ]

        if not any(re.search(pattern, text) for pattern in hostname_patterns):
            add(
                "warning",
                "HOSTNAME_MISSING",
                "Hostname atau system identity tidak ditemukan."
            )

        # Interface shutdown indicators
        shutdown_lines = re.findall(
            r"(?im)^\s*shutdown\s*$",
            text
        )

        if shutdown_lines:
            add(
                "info",
                "INTERFACE_SHUTDOWN",
                f"Ditemukan {len(shutdown_lines)} baris perintah shutdown.",
                evidence=f"{len(shutdown_lines)} shutdown directive(s)"
            )

        # Default SNMP community strings
        for community in ("public", "private"):
            pattern = rf"""(?im)^.*\bcommunity\s+["']?{community}["']?(?:\s|$).*"""
            matches = re.findall(pattern, text)
            if matches:
                add(
                    "critical",
                    "SNMP_DEFAULT_COMMUNITY",
                    f"SNMP community default '{community}' ditemukan.",
                    evidence=matches[0].strip()[:200]
                )

        # Telnet access indicators
        telnet_patterns = [
            r"(?im)^.*transport\s+input\s+.*\btelnet\b.*$",
            r"(?im)^.*protocol\s+inbound\s+telnet.*$",
            r"(?im)^.*service\s+telnet\s+disabled=no.*$",
        ]

        for pattern in telnet_patterns:
            match = re.search(pattern, text)
            if match:
                add(
                    "warning",
                    "TELNET_ENABLED",
                    "Indikasi akses Telnet ditemukan pada konfigurasi.",
                    evidence=match.group(0).strip()[:200]
                )
                break

        # Potential plaintext password directives.
        # This is a heuristic; encrypted hashes may also match.
        password_pattern = (
            r"(?im)^\s*(?:enable\s+password|"
            r"username\s+\S+\s+password|"
            r"password)\s+\S+"
        )
        password_match = re.search(password_pattern, text)

        if password_match:
            add(
                "warning",
                "PASSWORD_DIRECTIVE_FOUND",
                "Directive password ditemukan. Periksa apakah nilainya "
                "tersimpan dalam bentuk plaintext atau sudah terenkripsi.",
                evidence=password_match.group(0).strip()[:200]
            )

        severity_order = {"critical": 0, "warning": 1, "info": 2}
        findings.sort(key=lambda item: severity_order[item["severity"]])

        summary = {
            "total": len(findings),
            "critical": sum(f["severity"] == "critical" for f in findings),
            "warning": sum(f["severity"] == "warning" for f in findings),
            "info": sum(f["severity"] == "info" for f in findings),
        }

        return {
            "device_type": device_type,
            "status": "issues_found" if findings else "passed",
            "summary": summary,
            "findings": findings,
        }
