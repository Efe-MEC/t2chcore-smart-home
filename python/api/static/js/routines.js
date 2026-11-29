import { createAutomation, getRoutines } from "./api.js";
import { addAutomation } from "./automations.js";
import { showNotice } from "./ui.js";

const $ = (id) => document.getElementById(id);
const CONTROLLABLE = new Set(["light", "switch"]);
const RELOAD_MS = 10 * 60 * 1000;

const LEAD_OPTIONS = [
    { value: 0, label: "Odaya girince aç" },
    { value: 15, label: "15 dk önceden aç" },
    { value: 30, label: "30 dk önceden aç" },
];

let learned = { routines: [], observed_days: 0, lookback_days: 14, min_days: 4 };
let devices = [];
let deviceSignature = "";
// Picker choices per routine survive re-renders (key: room@time).
const choices = new Map();

function el(tag, className = "", text = "") {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text) element.textContent = text;
    return element;
}

function keyOf(routine) {
    return `${routine.room}@${routine.time}`;
}

function candidates(routine) {
    // Devices in the routine's room first, then the rest.
    return devices
        .filter((device) => CONTROLLABLE.has(device.type) && device.id !== "alarm-buzzer")
        .sort((a, b) =>
            (a.room === routine.room ? 0 : 1) - (b.room === routine.room ? 0 : 1)
            || String(a.name).localeCompare(String(b.name), "tr"));
}

function renderSummary() {
    const summary = $("routine-summary");
    if (!summary) return;
    summary.textContent = learned.observed_days
        ? `Son ${learned.lookback_days} günde ${learned.observed_days} günlük varlık verisinden öğrenildi.`
        : "Varlık sensörlerinden öğrenilen günlük alışkanlıklar";
}

function render() {
    const list = $("routine-list");
    if (!list) return;
    renderSummary();

    if (!learned.routines.length) {
        const text = learned.observed_days
            ? `Henüz rutin yok. Bir oda girişi en az ${learned.min_days} farklı günde aynı saatlerde tekrar edince burada görünür.`
            : "Henüz varlık verisi yok. mmWave varlık düğümü odaya girişleri bildirdikçe sistem alışkanlıkları öğrenir.";
        list.replaceChildren(el("div", "empty", text));
        return;
    }

    list.replaceChildren(...learned.routines.map(renderRoutine));
}

function renderRoutine(routine) {
    const row = el("div", "automation-row routine-row");

    const text = el("div", "automation-text");
    text.append(
        el("div", "automation-device", `${routine.room_name} · ~${routine.time}`),
        el("div", "automation-rule",
            `Son ${learned.lookback_days} günde ${routine.days} gün tekrarlandı`
            + (routine.weekdays_only ? " · hafta içi" : "")),
    );
    row.append(text);

    const actions = el("div", "routine-actions");

    if (routine.automation_ids?.length) {
        actions.append(el("span", "routine-done", "✓ Otomasyon kurulu"));
        row.append(actions);
        return row;
    }

    const key = keyOf(routine);
    const choice = choices.get(key) || {};
    const options = candidates(routine);

    const deviceSelect = el("select");
    deviceSelect.setAttribute("aria-label", `${routine.room_name} ${routine.time} rutini için cihaz`);
    if (!options.length) {
        deviceSelect.append(new Option("Uygun cihaz yok", ""));
        deviceSelect.disabled = true;
    } else {
        for (const device of options) deviceSelect.append(new Option(device.name || device.id, device.id));
        if (options.some((device) => device.id === choice.device)) deviceSelect.value = choice.device;
    }

    const leadSelect = el("select");
    leadSelect.setAttribute("aria-label", "Ne zaman açılsın");
    for (const option of LEAD_OPTIONS) leadSelect.append(new Option(option.label, String(option.value)));
    if (choice.lead !== undefined) leadSelect.value = String(choice.lead);

    const remember = () => choices.set(key, { device: deviceSelect.value, lead: Number(leadSelect.value) });
    deviceSelect.addEventListener("change", remember);
    leadSelect.addEventListener("change", remember);

    const button = el("button", "button button-primary", "Otomasyona çevir");
    button.type = "button";
    button.disabled = !options.length;
    button.addEventListener("click", () => convert(routine, deviceSelect.value, Number(leadSelect.value), button));

    actions.append(deviceSelect, leadSelect, button);
    row.append(actions);
    return row;
}

async function convert(routine, deviceId, leadMin, button) {
    if (!deviceId) return;
    button.disabled = true;
    try {
        const result = await createAutomation({
            kind: "routine",
            device_id: deviceId,
            params: {
                room: routine.room,
                time: routine.time,
                window_min: routine.window_min,
                lead_min: leadMin,
                weekdays_only: routine.weekdays_only,
            },
        });
        choices.delete(keyOf(routine));
        addAutomation(result.automation);
        showNotice("Rutin otomasyona çevrildi.");
    } catch (error) {
        button.disabled = false;
        showNotice(error.message || "Otomasyon kaydedilemedi.", "error");
    }
}

export async function loadRoutines() {
    try {
        learned = await getRoutines();
    } catch (error) {
        console.error("Rutinler yüklenemedi:", error);
    }
    render();
}

/** Keep the device pickers in sync; re-render only when the choice list changes. */
export function setRoutineDevices(list) {
    devices = list;
    const signature = list
        .filter((device) => CONTROLLABLE.has(device.type))
        .map((device) => `${device.id}=${device.name}@${device.room}`)
        .sort()
        .join("|");
    if (signature !== deviceSignature) {
        deviceSignature = signature;
        render();
    }
}

export function initializeRoutines() {
    window.addEventListener("automations:changed", () => void loadRoutines());
    setInterval(() => void loadRoutines(), RELOAD_MS);
}
