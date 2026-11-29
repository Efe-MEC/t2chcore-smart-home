import {
    createAutomation,
    deleteAutomation,
    getAutomations,
    setAutomationEnabled,
} from "./api.js";
import { showNotice } from "./ui.js";

const $ = (id) => document.getElementById(id);
const CONTROLLABLE = new Set(["light", "switch"]);

let automations = [];
let devicesById = new Map();
let confirmingDeleteId = null;
let confirmTimer = null;

function deviceName(id) {
    return devicesById.get(id)?.name || id;
}

function render() {
    const list = $("automation-list");
    if (!list) return;

    if (!automations.length) {
        const empty = document.createElement("div");
        empty.className = "empty";
        empty.textContent = "Henüz otomasyon yok. Aşağıdan bir kural ekleyebilirsin.";
        list.replaceChildren(empty);
        return;
    }

    list.replaceChildren(...automations.map((automation) => {
        const row = document.createElement("div");
        row.className = "automation-row";
        row.dataset.enabled = String(automation.enabled);

        const text = document.createElement("div");
        text.className = "automation-text";
        const device = document.createElement("div");
        device.className = "automation-device";
        device.textContent = deviceName(automation.device_id);
        const rule = document.createElement("div");
        rule.className = "automation-rule";
        rule.textContent = automation.description;
        text.append(device, rule);

        const toggle = document.createElement("button");
        toggle.type = "button";
        toggle.className = "switch";
        toggle.setAttribute("role", "switch");
        toggle.setAttribute("aria-checked", String(automation.enabled));
        toggle.setAttribute("aria-label", `${deviceName(automation.device_id)}: ${automation.description}`);
        toggle.addEventListener("click", () => toggleAutomation(automation, toggle));

        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "button button-danger delete-button";
        remove.textContent = confirmingDeleteId === automation.id ? "Emin misin?" : "Sil";
        remove.addEventListener("click", () => removeAutomation(automation, remove));

        row.append(text, toggle, remove);
        return row;
    }));
}

async function toggleAutomation(automation, button) {
    button.disabled = true;
    try {
        const result = await setAutomationEnabled(automation.id, !automation.enabled);
        automations = automations.map((item) => (item.id === automation.id ? result.automation : item));
        render();
    } catch (error) {
        button.disabled = false;
        showNotice(error.message || "Otomasyon güncellenemedi.", "error");
    }
}

async function removeAutomation(automation, button) {
    if (confirmingDeleteId !== automation.id) {
        confirmingDeleteId = automation.id;
        button.textContent = "Emin misin?";
        clearTimeout(confirmTimer);
        confirmTimer = setTimeout(() => {
            confirmingDeleteId = null;
            render();
        }, 4000);
        return;
    }

    confirmingDeleteId = null;
    clearTimeout(confirmTimer);
    button.disabled = true;

    try {
        await deleteAutomation(automation.id);
        automations = automations.filter((item) => item.id !== automation.id);
        render();
        window.dispatchEvent(new CustomEvent("automations:changed"));
        showNotice("Otomasyon silindi.");
    } catch (error) {
        button.disabled = false;
        showNotice(error.message || "Otomasyon silinemedi.", "error");
    }
}

function updateKindFields() {
    const kind = $("automation-kind")?.value || "schedule";
    document.querySelectorAll("#automation-form [data-for]").forEach((field) => {
        field.hidden = field.dataset.for !== kind;
    });
}

/** Keep the device picker in sync with the device list. */
let namesSignature = "";

export function setAutomationDevices(devices) {
    devicesById = new Map(devices.map((device) => [device.id, device]));

    const select = $("automation-device");
    if (select) {
        const current = select.value;
        const options = devices
            .filter((device) => CONTROLLABLE.has(device.type) && device.id !== "alarm-buzzer")
            .sort((a, b) => String(a.name).localeCompare(String(b.name), "tr"))
            .map((device) => {
                const option = document.createElement("option");
                option.value = device.id;
                option.textContent = device.name || device.id;
                return option;
            });

        const signature = options.map((option) => `${option.value}=${option.textContent}`).join("|");
        if (select.dataset.signature !== signature) {
            select.replaceChildren(...options);
            select.dataset.signature = signature;
            if (options.some((option) => option.value === current)) select.value = current;
        }
    }

    // Re-render only when a device name changed, not on every sensor report.
    const names = devices.map((device) => `${device.id}=${device.name}`).sort().join("|");
    if (names !== namesSignature) {
        namesSignature = names;
        render();
    }
}

/** Show an automation created elsewhere (e.g. from a learned routine). */
export function addAutomation(automation) {
    automations = [...automations, automation];
    render();
    window.dispatchEvent(new CustomEvent("automations:changed"));
}

export async function loadAutomations() {
    try {
        automations = await getAutomations();
    } catch (error) {
        console.error("Otomasyonlar yüklenemedi:", error);
    }
    render();
}

export function initializeAutomationForm() {
    const form = $("automation-form");
    if (!form) return;

    $("automation-kind")?.addEventListener("change", updateKindFields);
    updateKindFields();

    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        const submit = form.querySelector('button[type="submit"]');
        if (submit?.disabled) return;
        if (submit) submit.disabled = true;

        const kind = $("automation-kind").value;
        const params = kind === "schedule"
            ? { time: $("automation-time").value, state: $("automation-state").value }
            : kind === "presence"
                ? {
                    off_after_min: Number($("automation-off-after").value),
                    dark_threshold: Number($("automation-dark").value),
                }
                : { threshold: Number($("automation-threshold").value) };

        try {
            const result = await createAutomation({
                kind,
                device_id: $("automation-device").value,
                params,
            });
            addAutomation(result.automation);
            showNotice("Otomasyon kaydedildi.");
        } catch (error) {
            showNotice(error.message || "Otomasyon kaydedilemedi.", "error");
        } finally {
            if (submit) submit.disabled = false;
        }
    });
}
