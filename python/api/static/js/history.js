import { getEvents } from "./api.js";

const MAX_SHOWN = 30;

let events = [];

function formatTime(ts) {
    const date = new Date(ts);
    if (Number.isNaN(date.getTime())) return "";

    const today = new Date();
    const sameDay = date.toDateString() === today.toDateString();
    const time = date.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });

    return sameDay
        ? time
        : `${date.toLocaleDateString("tr-TR", { day: "numeric", month: "short" })} ${time}`;
}

function render() {
    const list = document.getElementById("event-list");
    if (!list) return;

    if (!events.length) {
        const empty = document.createElement("li");
        empty.className = "empty";
        empty.textContent = "Henüz kayıtlı olay yok.";
        list.replaceChildren(empty);
        return;
    }

    list.replaceChildren(...events.slice(0, MAX_SHOWN).map((event) => {
        const item = document.createElement("li");
        item.className = "event";
        item.dataset.level = event.level;

        const time = document.createElement("time");
        time.className = "event-time";
        time.dateTime = event.ts;
        time.textContent = formatTime(event.ts);

        const dot = document.createElement("span");
        dot.className = "event-dot";
        dot.setAttribute("aria-hidden", "true");

        const text = document.createElement("span");
        text.className = "event-text";
        text.textContent = event.message;

        item.append(time, dot, text);
        return item;
    }));
}

export async function loadHistory() {
    try {
        events = await getEvents(MAX_SHOWN);
    } catch (error) {
        console.error("Olay geçmişi yüklenemedi:", error);
    }
    render();
}

/** A new event pushed over the WebSocket. */
export function addEvent(event) {
    if (!event || events.some((item) => item.id === event.id)) return;
    events = [event, ...events].slice(0, MAX_SHOWN);
    render();
}
