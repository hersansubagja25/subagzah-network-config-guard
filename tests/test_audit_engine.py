import pytest

from core.audit_engine import AuditEngine


@pytest.fixture
def engine():
    return AuditEngine()


def test_clean_config_passes(engine):
    config = """
hostname ROUTER-01
interface Loopback0
 ip address 192.0.2.1 255.255.255.255
"""
    result = engine.audit(config, "cisco")

    assert result["status"] == "passed"
    assert result["summary"]["total"] == 0


def test_missing_hostname_detected(engine):
    result = engine.audit("interface Loopback0\n no shutdown\n")

    codes = [item["code"] for item in result["findings"]]
    assert "HOSTNAME_MISSING" in codes


def test_default_snmp_community_detected(engine):
    config = """
hostname ROUTER-01
snmp-server community public RO
"""
    result = engine.audit(config)

    codes = [item["code"] for item in result["findings"]]
    assert "SNMP_DEFAULT_COMMUNITY" in codes
    assert result["summary"]["critical"] == 1


def test_telnet_detected(engine):
    config = """
hostname ROUTER-01
line vty 0 4
 transport input telnet
"""
    result = engine.audit(config)

    codes = [item["code"] for item in result["findings"]]
    assert "TELNET_ENABLED" in codes


def test_shutdown_directive_detected(engine):
    config = """
hostname ROUTER-01
interface GigabitEthernet0/1
 shutdown
"""
    result = engine.audit(config)

    codes = [item["code"] for item in result["findings"]]
    assert "INTERFACE_SHUTDOWN" in codes


def test_empty_config_rejected(engine):
    with pytest.raises(ValueError):
        engine.audit("")


def test_password_directive_flagged_for_review(engine):
    config = """
hostname ROUTER-01
enable password example123
"""
    result = engine.audit(config)

    codes = [item["code"] for item in result["findings"]]
    assert "PASSWORD_DIRECTIVE_FOUND" in codes
