const $ = (id) => document.getElementById(id);

let toastTimer = null;

/** Show a short message at the bottom of the screen. */
export function showNotice(message, type = "success") {
    const toast = $("toast");

    if (!toast) {
        console.info("[T2chCore]", message);
        return;
    }

    toast.textContent = message;
    toast.dataset.type = type;
    toast.setAttribute("role", type === "error" ? "alert" : "status");
    toast.hidden = false;

    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
        toast.hidden = true;
    }, type === "error" ? 6000 : 3500);
}

/** state: "ok" | "bad" | "pending" */
export function setPill(id, state, text) {
    const pill = $(id);
    if (!pill) return;

    pill.dataset.state = state;
    pill.title = text;

    const label = pill.querySelector(".pill-text");
    if (label) label.textContent = text;
}

export function updateConnectionStatus(health) {
    if (!health) {
        setPill("mqtt-pill", "bad", "API'ye ulaşılamıyor");
        return;
    }

    setPill(
        "mqtt-pill",
        health.mqtt ? "ok" : "bad",
        health.mqtt ? "MQTT bağlı" : "MQTT bağlı değil"
    );
}

export function updateLastUpdated() {
    const element = $("last-updated");

    if (element) {
        element.textContent =
            "Son güncelleme " +
            new Date().toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    }
}

export function startClock() {
    const clock = $("clock");
    if (!clock) return;

    const tick = () => {
        const now = new Date();
        clock.textContent = now.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
        clock.dateTime = now.toISOString();
    };

    tick();
    setInterval(tick, 15000);
}

export function setButtonBusy(button, busy) {
    if (!button) return;
    button.disabled = busy;
    button.setAttribute("aria-busy", String(busy));
}
