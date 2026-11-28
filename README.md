# subagzah-network-config-guard

# SUBAGZAH Network Config Guard

A lightweight network configuration management and auditing tool built with Python and Flask.

SUBAGZAH Network Config Guard helps network engineers collect device configurations through SSH, create secure backups, verify configuration integrity, compare configuration changes, and perform basic security audits.

## Features

- Device Inventory Management
- SSH-based Configuration Collector
- Automated Configuration Backup
- SHA-256 Backup Integrity Verification
- Configuration Diff
- Basic Configuration Security Audit
- REST API
- Web-based Dashboard

## Architecture

```text
subagzah-network-config-guard/
├── app.py
├── config/
├── collectors/
├── core/
├── tests/
├── templates/
├── static/
├── storage/
└── requirements.txt
