import { getDashboardData, getHealth } from "./api.js";
import { renderDevices, sendBuzzerCommand } from "./devices.js";
import { initializeDeviceForm } from "./device-form.js";
import { initializeAssistant } from "./assistant.js";
import { addEvent, loadHistory } from "./history.js";
import {
    initializeAutomationForm,
    loadAutomations,
    setAutomationDevices,
} from "./automations.js";
import { initializeRoutines, loadRoutines, setRoutineDevices } from "./routines.js";
import {
    setPill,
    showNotice,
    startClock,
    updateConnectionStatus,
} from "./ui.js";
import { connectWebSocket, disconnectWebSocket } from "./websocket.js";

const HEALTH_POLL_MS = 30000;

let refreshInProgress = false;
let refreshRequested = false;

async function loadDashboard({ announce = false } = {}) {
    if (refreshInProgress) {
        refreshRequested = true;
        return;
    }

    refreshInProgress = true;

    try {
        const { health, devices } = await getDashboardData();
        updateConnectionStatus(health);
        renderDevices(devices);
        setAutomationDevices(devices);
        setRoutineDevices(devices);
        if (announce) showNotice("Veriler yenilendi.");
    } catch (error) {
        updateConnectionStatus(null);
        showNotice(error.message || "Veriler yüklenemedi.", "error");
    } finally {
        refreshInProgress = false;

        if (refreshRequested) {
            refreshRequested = false;
            void loadDashboard();
        }
    }
}

async function pollHealth() {
    try {
        updateConnectionStatus(await getHealth());
    } catch {
        updateConnectionStatus(null);
    }
}

function initializeControls() {
    document.getElementById("refresh-button")?.addEventListener("click", () => {
        void loadDashboard({ announce: true });
    });

    document.getElementById("alarm-mute")?.addEventListener("click", () => {
        void sendBuzzerCommand("OFF");
    });
    document.getElementById("buzzer-mute")?.addEventListener("click", () => {
        void sendBuzzerCommand("OFF");
    });
    document.getElementById("buzzer-test")?.addEventListener("click", () => {
        void sendBuzzerCommand("ON");
    });

    const editToggle = document.getElementById("edit-toggle");
    editToggle?.addEventListener("click", () => {
        const editing = document.body.classList.toggle("editing");
        editToggle.setAttribute("aria-pressed", String(editing));
        editToggle.textContent = editing ? "Bitti" : "Düzenle";
    });

    window.addEventListener("devices:refresh", () => {
        void loadDashboard();
    });
}

function initializeRealtimeUpdates() {
    connectWebSocket({
        onDevices(devices) {
            renderDevices(devices);
            setAutomationDevices(devices);
            setRoutineDevices(devices);
        },
        onEvent(event) {
            addEvent(event);
        },
        onStatus(status) {
            if (status === "connected") {
                setPill("live-pill", "ok", "Canlı bağlantı");
            } else if (status === "disconnected") {
                setPill("live-pill", "bad", "Canlı bağlantı yok, yeniden deneniyor");
            }
        },
    });
}

async function initializeApplication() {
    startClock();
    initializeControls();
    initializeDeviceForm();
    initializeAutomationForm();
    initializeRoutines();
    initializeRealtimeUpdates();

    await loadDashboard();
    await Promise.all([loadAutomations(), loadHistory(), loadRoutines()]);
    setInterval(pollHealth, HEALTH_POLL_MS);

    await initializeAssistant();
}

window.addEventListener("beforeunload", disconnectWebSocket);

void initializeApplication();
