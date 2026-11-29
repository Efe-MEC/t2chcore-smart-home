import {
    deleteDevice as deleteDeviceRequest,
    sendDeviceCommand,
} from "./api.js";
import { showNotice, updateLastUpdated } from "./ui.js";

const $ = (id) => document.getElementById(id);

// Devices published by the UNO Q sensor gateway (python/sensor_gateway.py).
export const BUZZER_ID = "alarm-buzzer";

const SAFETY = [
    { id: "gas-sensor", name: "Doğalgaz", icon: "flame" },
    { id: "quake-sensor", name: "Deprem", icon: "quake" },
    { id: "water-tank", name: "Su deposu", icon: "drop" },
];
const SAFETY_IDS = new Set([...SAFETY.map((item) => item.id), BUZZER_ID]);

const ROOM_NAMES = {
    "living-room": "Salon",
    bedroom: "Yatak Odası",
    kitchen: "Mutfak",
    bathroom: "Banyo",
    hallway: "Koridor",
    balcony: "Balkon",
    office: "Çalışma Odası",
    other: "Diğer",
};
const ROOM_ORDER = Object.keys(ROOM_NAMES);

const ICONS = {
    flame: '<path d="M12 3c1 4 5 5.5 5 10a5 5 0 0 1-10 0c0-2.5 1.5-3.5 2-5.5.8 1.2 1.5 1.8 2 2 .5-2 .3-4.2 1-6.5Z"/>',
    quake: '<path d="M2 12h4l2-5 3 10 3-12 2 7h6"/>',
    drop: '<path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11Z"/>',
    light: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3Z"/>',
    switch: '<rect x="5" y="3" width="14" height="18" rx="3"/><path d="M12 7v5"/>',
    sensor: '<circle cx="12" cy="12" r="3"/><path d="M6.3 6.3a8 8 0 0 0 0 11.4M17.7 6.3a8 8 0 0 1 0 11.4"/>',
    thermostat: '<path d="M10 14V5a2 2 0 1 1 4 0v9a4 4 0 1 1-4 0Z"/>',
    presence: '<circle cx="12" cy="7" r="3"/><path d="M6 20a6 6 0 0 1 12 0M3 9a10 10 0 0 1 2-4.5M21 9a10 10 0 0 0-2-4.5"/>',
    voice: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    unknown: '<rect x="4" y="4" width="16" height="16" rx="4"/><path d="M12 9v4m0 3v.5"/>',
};

function svgIcon(name) {
    const wrapper = document.createElement("span");
    wrapper.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ICONS.unknown}</svg>`;
    return wrapper.firstElementChild;
}

function el(tag, className = "", text = "") {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text) element.textContent = text;
    return element;
}

function roomName(room) {
    return ROOM_NAMES[room] || String(room || "Genel").replaceAll("-", " ");
}

// Readable labels for sensor states that are words, not numbers.
const STATE_LABELS = {
    OCCUPIED: "Biri var",
    EMPTY: "Boş",
    LISTENING: "Dinliyor",
    NO_MIC: "Mikrofon yok",
    DISABLED: "Kapalı",
};

function isPresence(device) {
    const state = stateOf(device);
    return device.type === "presence" || state === "OCCUPIED" || state === "EMPTY";
}

function iconFor(device) {
    if (isPresence(device)) return "presence";
    if (device.id === "voice-hub") return "voice";
    return ICONS[device.type] ? device.type : "unknown";
}

function stateOf(device) {
    return String(device?.state ?? "unknown").trim().toUpperCase();
}

// ------------------------------------------------------------ safety

/** Returns { level: ok|info|warn|alarm|off, label, detail, alarm: bool } */
function safetyStatus(id, device) {
    if (!device) {
        return { level: "off", label: "Kayıtlı değil", detail: "Bu sensör panelde yok." };
    }

    const state = stateOf(device);

    if (id === "quake-sensor" && state === "NO_SENSOR") {
        return { level: "warn", label: "Sensör yok", detail: "Modulino Movement takılı değil." };
    }

    if (!device.online) {
        return { level: "off", label: "Çevrimdışı", detail: "Karttan veri gelmiyor." };
    }

    if (id === "gas-sensor") {
        if (state === "ALARM") return { level: "alarm", alarm: true, label: "Gaz algılandı", detail: "Pencereleri aç, ateş yakma, elektrik anahtarlarına dokunma." };
        if (state === "WARMUP") return { level: "info", label: "Isınıyor", detail: "Sensör ilk 3 dakika ölçüm yapmaz." };
        if (state === "NORMAL") return { level: "ok", label: "Normal", detail: "Gaz algılanmadı." };
    }

    if (id === "quake-sensor") {
        if (state === "ALARM") return { level: "alarm", alarm: true, label: "Sarsıntı", detail: "Çök, kapan, tutun. Sarsıntı bitince binayı terk et." };
        if (state === "NORMAL") return { level: "ok", label: "Normal", detail: "Sarsıntı yok." };
    }

    if (id === "water-tank") {
        if (state === "HIGH") return { level: "alarm", alarm: true, label: "Taşma", detail: "Su üst seviyeye ulaştı." };
        if (state === "LOW") return { level: "warn", alarm: true, label: "Su azaldı", detail: "Depo alt seviyenin altında." };
        if (state === "NORMAL") return { level: "ok", label: "Normal", detail: "Seviye normal." };
    }

    return { level: "off", label: "Veri yok", detail: `Bilinmeyen durum: ${state}` };
}

function renderSafety(byId) {
    const grid = $("safety-grid");
    const active = [];

    grid.replaceChildren(...SAFETY.map((item) => {
        const status = safetyStatus(item.id, byId.get(item.id));
        if (status.alarm) active.push({ ...item, ...status });

        const tile = el("article", "safety-tile");
        tile.dataset.level = status.level;

        const icon = el("div", "safety-icon");
        icon.append(svgIcon(item.icon));

        tile.append(
            icon,
            el("div", "safety-name", item.name),
            el("div", "safety-state", status.label),
            el("div", "safety-detail", status.detail),
        );
        return tile;
    }));

    const buzzer = byId.get(BUZZER_ID);
    const buzzerState = $("buzzer-state");
    const buzzerOnline = buzzer?.online === true;
    const ringing = buzzerOnline && stateOf(buzzer) === "ON";

    buzzerState.dataset.level = !buzzerOnline ? "off" : ringing ? "alarm" : "ok";
    buzzerState.textContent = !buzzer
        ? "Kayıtlı değil"
        : !buzzerOnline ? "Kart çevrimdışı" : ringing ? "Çalıyor" : "Sessiz";

    $("buzzer-test").disabled = !buzzerOnline;
    $("buzzer-mute").disabled = !buzzerOnline || !ringing;

    renderAlarmBanner(active, buzzerOnline);

    const summary = $("safety-summary");
    if (active.length) {
        summary.textContent = `${active.length} uyarı aktif.`;
    } else if (SAFETY.every((item) => safetyStatus(item.id, byId.get(item.id)).level === "ok")) {
        summary.textContent = "Her şey yolunda.";
    } else {
        summary.textContent = "Alarm yok. Bazı sensörlerden veri gelmiyor.";
    }
}

function renderAlarmBanner(active, buzzerOnline) {
    const banner = $("alarm-banner");

    if (!active.length) {
        banner.hidden = true;
        document.title = "T2chCore Ev Paneli";
        return;
    }

    // Most severe first: real alarms before warnings.
    active.sort((a, b) => (a.level === "alarm" ? 0 : 1) - (b.level === "alarm" ? 0 : 1));

    $("alarm-title").textContent = active.length === 1
        ? `${active[0].name}: ${active[0].label}`
        : `${active.length} alarm: ${active.map((item) => item.label).join(", ")}`;
    $("alarm-detail").textContent = active[0].detail;
    $("alarm-mute").disabled = !buzzerOnline;

    banner.hidden = false;
    document.title = `⚠ ${active[0].label} · T2chCore`;
}

// ------------------------------------------------------------ device cards

const pendingCommands = new Map();
// Sensor reports re-render the cards every few seconds, so UI state that must
// survive a re-render (delete confirmation, keyboard focus) lives here.
let confirmingDeleteId = null;
let confirmTimer = null;

function controllable(device) {
    if (device.type === "sensor" || device.type === "presence") return false;
    // Unregistered nodes (type "unknown") are recognised by what they report.
    return !(stateOf(device) in STATE_LABELS);
}

function renderDeviceCard(device) {
    const online = device.online === true;
    const state = stateOf(device);
    const isOn = state === "ON";
    const kind = controllable(device) ? "control" : "sensor";

    const card = el("article", "device-card");
    card.dataset.online = String(online);
    card.dataset.kind = kind;
    card.dataset.on = String(online && ((kind === "control" && isOn) || state === "OCCUPIED"));

    const icon = el("div", "device-icon");
    icon.append(svgIcon(iconFor(device)));

    const identity = el("div", "device-identity");
    const meta = el("div", "device-meta");
    meta.append(el("span", "dot"), document.createTextNode(online ? "Çevrimiçi" : "Çevrimdışı"));
    identity.append(el("div", "device-name", device.name || device.id), meta);

    const top = el("div", "device-top");
    top.append(icon, identity);

    const body = el("div", "device-body");

    if (kind === "control") {
        const label = state === "ON" ? "Açık" : state === "OFF" ? "Kapalı" : "Bilinmiyor";
        body.append(el("div", `device-value${state === "ON" || state === "OFF" ? "" : " is-muted"}`, label));

        const toggle = el("button", "switch");
        toggle.type = "button";
        toggle.setAttribute("role", "switch");
        toggle.setAttribute("aria-checked", String(isOn));
        toggle.setAttribute("aria-label", `${device.name || device.id} ${isOn ? "kapat" : "aç"}`);
        toggle.dataset.focusKey = `toggle:${device.id}`;
        toggle.disabled = !online;
        toggle.title = online ? "" : "Cihaz çevrimdışı";
        if (pendingCommands.has(device.id)) toggle.setAttribute("aria-busy", "true");
        toggle.addEventListener("click", () => toggleDevice(device, isOn ? "OFF" : "ON", toggle));
        body.append(toggle);
    } else {
        const percent = /^(\d{1,3})%$/.exec(state);
        if (percent) {
            const wrap = el("div", "");
            wrap.style.flex = "1";
            wrap.append(el("div", "device-value", `${percent[1]}%`));
            const meter = el("div", "meter");
            const fill = el("span");
            fill.style.width = `${Math.min(100, Number(percent[1]))}%`;
            meter.append(fill);
            wrap.append(meter);
            body.append(wrap);
        } else {
            const known = state && state !== "UNKNOWN";
            const label = STATE_LABELS[state] || device.state;
            body.append(el("div", `device-value${known ? "" : " is-muted"}`, known ? label : "Veri yok"));
        }
    }

    const footer = el("div", "device-footer");
    footer.append(el("span", "device-id", device.id));

    const confirming = confirmingDeleteId === device.id;
    const remove = el("button", "button button-danger delete-button", confirming ? "Emin misin?" : "Sil");
    remove.type = "button";
    remove.dataset.focusKey = `delete:${device.id}`;
    remove.addEventListener("click", () => confirmDelete(device, remove));
    footer.append(remove);

    card.append(top, body, footer);
    return card;
}

async function toggleDevice(device, desired, button) {
    if (pendingCommands.has(device.id)) return;

    button.setAttribute("aria-busy", "true");
    // The real state arrives later over MQTT; clear the busy mark after a while.
    pendingCommands.set(device.id, setTimeout(() => {
        pendingCommands.delete(device.id);
        button.removeAttribute("aria-busy");
    }, 5000));

    try {
        await sendDeviceCommand(device.id, desired);
        showNotice(`${device.name}: ${desired === "ON" ? "açma" : "kapatma"} komutu gönderildi.`);
    } catch (error) {
        clearTimeout(pendingCommands.get(device.id));
        pendingCommands.delete(device.id);
        button.removeAttribute("aria-busy");
        showNotice(error.message || "Komut gönderilemedi.", "error");
    }
}

function confirmDelete(device, button) {
    if (confirmingDeleteId !== device.id) {
        confirmingDeleteId = device.id;
        button.textContent = "Emin misin?";
        clearTimeout(confirmTimer);
        confirmTimer = setTimeout(() => {
            confirmingDeleteId = null;
            const current = document.querySelector(`[data-focus-key="delete:${CSS.escape(device.id)}"]`);
            if (current) current.textContent = "Sil";
        }, 4000);
        return;
    }

    confirmingDeleteId = null;
    clearTimeout(confirmTimer);
    button.disabled = true;
    deleteDeviceRequest(device.id)
        .then(() => {
            showNotice(`${device.name || device.id} silindi.`);
            window.dispatchEvent(new CustomEvent("devices:refresh"));
        })
        .catch((error) => {
            button.disabled = false;
            showNotice(error.message || "Cihaz silinemedi.", "error");
        });
}

function renderRooms(devices) {
    const list = $("room-list");
    const roomDevices = devices.filter((device) => !SAFETY_IDS.has(device.id));

    if (!roomDevices.length) {
        const empty = el("div", "empty", "Henüz oda cihazı yok. Aşağıdan yeni cihaz ekleyebilirsin.");
        list.replaceChildren(empty);
        return;
    }

    const groups = new Map();
    for (const device of roomDevices) {
        const room = device.room || "other";
        if (!groups.has(room)) groups.set(room, []);
        groups.get(room).push(device);
    }

    const rank = (room) => {
        const index = ROOM_ORDER.indexOf(room);
        return index === -1 ? ROOM_ORDER.length : index;
    };
    const rooms = [...groups.keys()].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));

    list.replaceChildren(...rooms.map((room) => {
        const items = groups.get(room).sort((a, b) => String(a.name).localeCompare(String(b.name), "tr"));
        const section = el("section", "room");
        const head = el("div", "room-head");
        const title = el("h3", "", roomName(room));
        const radar = items.filter((device) => device.online && isPresence(device));
        if (radar.length) {
            const occupied = radar.some((device) => stateOf(device) === "OCCUPIED");
            const chip = el("span", "chip room-presence", occupied ? "Biri var" : "Boş");
            chip.dataset.level = occupied ? "ok" : "off";
            title.append(chip);
        }
        head.append(title, el("span", "", `${items.length} cihaz`));

        const grid = el("div", "device-grid");
        grid.append(...items.map(renderDeviceCard));

        section.append(head, grid);
        return section;
    }));
}

export function renderDevices(devices) {
    const byId = new Map(devices.map((device) => [device.id, device]));

    // A new report from a device ends its pending command.
    for (const [id, timer] of pendingCommands) {
        clearTimeout(timer);
        pendingCommands.delete(id);
    }

    const focusKey = document.activeElement?.dataset?.focusKey;

    renderSafety(byId);
    renderRooms(devices);

    if (focusKey) {
        document.querySelector(`[data-focus-key="${CSS.escape(focusKey)}"]`)?.focus();
    }

    const online = devices.filter((device) => device.online).length;
    $("device-summary").textContent = `${devices.length} cihaz · ${online} çevrimiçi`;

    updateLastUpdated();
}

export async function sendBuzzerCommand(state) {
    try {
        await sendDeviceCommand(BUZZER_ID, state);
        showNotice(state === "OFF"
            ? "Alarm 5 dakika susturuldu. Durum sürerse yeniden çalar."
            : "Test bip'i gönderildi.");
    } catch (error) {
        showNotice(error.message || "Buzzer'a komut gönderilemedi.", "error");
    }
}
