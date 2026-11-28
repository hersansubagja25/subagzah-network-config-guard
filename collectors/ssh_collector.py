import os
import socket
import paramiko


COMMANDS = {
    "frr": {
        "version": "show version",
        "interfaces": "show interface brief",
        "configuration": "show running-config"
    },
    "mikrotik": {
        "version": "/system resource print",
        "interfaces": "/interface print",
        "configuration": "/export terse"
    },
    "cisco": {
        "version": "show version",
        "interfaces": "show ip interface brief",
        "configuration": "show running-config"
    },
    "huawei": {
        "version": "display version",
        "interfaces": "display ip interface brief",
        "configuration": "display current-configuration"
    },
    "generic": {
        "version": "show version",
        "interfaces": "show interfaces",
        "configuration": "show running-config"
    },

    "linux": {
        "version": "uname -a",
        "interfaces": "ip -brief address",
        "configuration": "printf 'hostname %s\\n' \"$(hostname)\"; printf '\\n# Network interfaces\\n'; ip -brief address; printf '\\n# Hosts file\\n'; cat /etc/hosts"
    }
}


class SSHCollector:
    def __init__(self, known_hosts=None, timeout=8):
        self.known_hosts = known_hosts or os.path.expanduser(
            "~/.ssh/known_hosts"
        )
        self.timeout = timeout

    def collect(self, device, password=None, key_filename=None):
        device_id = device.get("id", "unknown")

        if not device.get("enabled", True):
            raise ValueError("Device is disabled")

        device_type = device.get("device_type")
        if device_type not in COMMANDS:
            raise ValueError("Unsupported device type")

        if not device.get("host") or not device.get("username"):
            raise ValueError("Device host and username are required")

        client = paramiko.SSHClient()
        client.load_system_host_keys()

        if os.path.isfile(self.known_hosts):
            client.load_host_keys(self.known_hosts)

        # Never automatically trust an unknown SSH host key.
        client.set_missing_host_key_policy(paramiko.RejectPolicy())

        try:
            use_agent = password is None and key_filename is None

            client.connect(
                hostname=device["host"],
                port=int(device.get("port", 22)),
                username=device["username"],
                password=password,
                key_filename=key_filename,
                timeout=self.timeout,
                banner_timeout=self.timeout,
                auth_timeout=self.timeout,
                look_for_keys=use_agent,
                allow_agent=use_agent
            )

            results = {}

            for name, command in COMMANDS[device_type].items():
                stdin, stdout, stderr = client.exec_command(
                    command,
                    timeout=self.timeout
                )

                output = stdout.read().decode(
                    "utf-8", errors="replace"
                )
                error = stderr.read().decode(
                    "utf-8", errors="replace"
                )
                exit_code = stdout.channel.recv_exit_status()

                results[name] = {
                    "command": command,
                    "output": output,
                    "error": error,
                    "exit_code": exit_code
                }

            return {
                "device_id": device_id,
                "status": "success",
                "results": results
            }

        except (paramiko.SSHException, socket.error, OSError, ValueError) as exc:
            # Avoid returning raw exception details that could contain
            # connection or authentication information.
            return {
                "device_id": device_id,
                "status": "failed",
                "error": f"SSH collection failed: {type(exc).__name__}"
            }

        finally:
            client.close()
