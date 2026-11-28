const byId = (id) => document.getElementById(id);

function createTextElement(tag, text, className = "") {
    const element = document.createElement(tag);
    element.textContent = text ?? "";
    if (className) element.className = className;
    return element;
}

async function loadDashboard() {
    try {
        const response = await fetch("/api/devices");
        if (!response.ok) throw new Error("Device API request failed");

        const data = await response.json();
        byId("total").textContent = data.total;

        const deviceContainer = byId("devices");
        const deviceSelect = byId("audit-device");

        deviceContainer.replaceChildren();
        deviceSelect.replaceChildren(
            new Option("Choose a device", "")
        );

        if (data.devices.length === 0) {
            deviceContainer.textContent = "No devices registered.";
        }

        for (const device of data.devices) {
            const row = document.createElement("div");
            row.className = "device-row";
            row.append(
                createTextElement("strong", device.name || device.id),
                createTextElement(
                    "span",
                    `${device.host || "No host"} · ${device.device_type || "generic"}`
                )
            );
            deviceContainer.append(row);

            deviceSelect.add(
                new Option(
                    `${device.name || device.id} (${device.id})`,
                    device.id
                )
            );
        }

        await loadBackupCount(data.devices);
        await loadAuditAlertCount(data.devices);
    } catch (error) {
        byId("devices").textContent = "Unable to load device inventory.";
        byId("audit-message").textContent = error.message;
    }
}

async function loadBackupCount(devices) {
    let total = 0;

    for (const device of devices) {
        try {
            const response = await fetch(
                `/api/backups?device_id=${encodeURIComponent(device.id)}`
            );
            if (response.ok) {
                const data = await response.json();
                total += data.total;
            }
        } catch (_) {
            // Keep dashboard available if a backup endpoint is unavailable.
        }
    }

    byId("backup-total").textContent = total;
    byId("change-total").textContent = "ON DEMAND";
}


async function loadAuditAlertCount(devices) {
    let total = 0;

    for (const device of devices) {
        try {
            const response = await fetch(
                `/api/audit/${encodeURIComponent(device.id)}`
            );

            if (!response.ok) continue;

            const report = await response.json();
            const summary = report.summary || {};
            total += (summary.critical || 0) + (summary.warning || 0);
        } catch (_) {
            // Continue loading other device reports.
        }
    }

    byId("audit-total").textContent = total;
}

function renderAudit(report) {
    const container = byId("audit-results");
    container.replaceChildren();

    const summary = report.summary || {};
    const status = summary.critical > 0
        ? "CRITICAL"
        : summary.warning > 0
            ? "WARNING"
            : summary.info > 0
                ? "INFO"
                : "PASS";

    container.append(
        createTextElement("h3", `AUDIT STATUS: ${status}`),
        createTextElement(
            "p",
            `Critical: ${summary.critical || 0} · ` +
            `Warning: ${summary.warning || 0} · ` +
            `Info: ${summary.info || 0}`
        ),
        createTextElement(
            "p",
            `Device: ${report.device_name || report.device_id || "Unknown"}`
        )
    );

    const findings = report.findings || [];

    if (findings.length === 0) {
        container.append(
            createTextElement("p", "No findings. Configuration passed these checks.")
        );
        return;
    }

    for (const finding of findings) {
        const item = document.createElement("article");
        item.className = `audit-finding ${finding.severity || "info"}`;

        item.append(
            createTextElement(
                "strong",
                `${String(finding.severity || "info").toUpperCase()} · ${finding.code}`
            ),
            createTextElement("p", finding.message),
            createTextElement("small", `Evidence: ${finding.evidence || "Not provided"}`)
        );

        container.append(item);
    }
}

byId("audit-form").addEventListener("submit", async (event) => {
    event.preventDefault();

    const deviceId = byId("audit-device").value;
    const configText = byId("config-text").value;
    const button = byId("audit-submit");
    const message = byId("audit-message");

    if (!deviceId || !configText.trim()) {
        message.textContent = "Select a device and provide a configuration snapshot.";
        return;
    }

    button.disabled = true;
    message.textContent = "Running configuration audit...";

    try {
        const response = await fetch("/api/audit", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                device_id: deviceId,
                config_text: configText
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Audit request failed");
        }

        renderAudit(result);
        byId("audit-total").textContent = (result.summary.critical || 0) + (result.summary.warning || 0);
        message.textContent = "Audit completed. Report saved.";
    } catch (error) {
        message.textContent = error.message;
    } finally {
        button.disabled = false;
    }
});

byId("audit-device").addEventListener("change", async (event) => {
    const deviceId = event.target.value;
    if (!deviceId) return;

    try {
        const response = await fetch(
            `/api/audit/${encodeURIComponent(deviceId)}`
        );

        if (!response.ok) return;

        const report = await response.json();
        renderAudit(report);
        byId("audit-total").textContent = (report.summary.critical || 0) + (report.summary.warning || 0);
        byId("audit-message").textContent = "Loaded saved audit report.";
    } catch (_) {
        byId("audit-message").textContent = "Unable to load saved audit report.";
    }
});

loadDashboard();
