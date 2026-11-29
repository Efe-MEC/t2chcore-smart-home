const API_BASE = "/api";

async function request(endpoint, options = {}) {
    const response = await fetch(`${API_BASE}${endpoint}`, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...options.headers
        }
    });

    if (!response.ok) {
        const body = await response.text();
        let detail = body;
        try {
            const parsed = JSON.parse(body);
            if (typeof parsed?.detail === "string") detail = parsed.detail;
        } catch {
            // Not JSON; show the raw text.
        }
        throw new Error(detail || `İstek başarısız (${response.status}).`);
    }

    if (response.status === 204) {
        return null;
    }

    return response.json();
}

export async function getDashboardData() {
    const [health, deviceData] = await Promise.all([
        request("/health"),
        request("/devices")
    ]);

    return {
        health,
        devices: deviceData.devices ?? []
    };
}

export async function getHealth() {
    return request("/health");
}

export async function getDevices() {
    const result = await request("/devices");
    return result.devices ?? [];
}

export async function createDevice(device) {
    return request("/devices", {
        method: "POST",
        body: JSON.stringify(device)
    });
}

export async function deleteDevice(deviceId) {
    return request(`/devices/${encodeURIComponent(deviceId)}`, {
        method: "DELETE"
    });
}

export async function sendDeviceCommand(deviceId, state) {
    return request(`/devices/${encodeURIComponent(deviceId)}/command`, {
        method: "POST",
        body: JSON.stringify({ state })
    });
}

export async function getAIHealth() {
    return request("/ai/health");
}

export async function sendAIMessage({ message, history = [] }) {
    return request("/ai/chat", {
        method: "POST",
        body: JSON.stringify({ message, history })
    });
}

export async function getEvents(limit = 30) {
    const result = await request(`/events?limit=${limit}`);
    return result.events ?? [];
}

export async function getAutomations() {
    const result = await request("/automations");
    return result.automations ?? [];
}

export async function createAutomation(automation) {
    return request("/automations", {
        method: "POST",
        body: JSON.stringify(automation),
    });
}

export async function setAutomationEnabled(id, enabled) {
    return request(`/automations/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify({ enabled }),
    });
}

export async function deleteAutomation(id) {
    return request(`/automations/${encodeURIComponent(id)}`, {
        method: "DELETE",
    });
}

export async function getRoutines() {
    return request("/routines");
}
