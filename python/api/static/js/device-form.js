import { createDevice } from "./api.js";
import { showNotice } from "./ui.js";

const $ = (id) => document.getElementById(id);

// Suggest an ID from the name: "Salon Lambası" -> "salon-lambasi".
function slugify(text) {
    const map = { ç: "c", ğ: "g", ı: "i", ö: "o", ş: "s", ü: "u" };
    return text
        .toLocaleLowerCase("tr-TR")
        .replace(/[çğıöşü]/g, (char) => map[char])
        .normalize("NFKD")
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-+|-+$/g, "")
        .slice(0, 80);
}

export function initializeDeviceForm() {
    const form = $("device-form");
    const nameInput = $("device-name-input");
    const idInput = $("device-id");

    if (!form) {
        console.warn("Cihaz formu bulunamadı.");
        return;
    }

    // Fill the ID from the name until the user edits the ID themselves.
    let idEdited = false;
    idInput?.addEventListener("input", () => {
        idEdited = idInput.value.trim() !== "";
    });
    nameInput?.addEventListener("input", () => {
        if (!idEdited && idInput) idInput.value = slugify(nameInput.value);
    });

    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        const submitButton = form.querySelector('button[type="submit"]');
        if (submitButton?.disabled) return;
        if (submitButton) submitButton.disabled = true;

        const device = {
            name: nameInput?.value.trim() || "",
            id: idInput?.value.trim().toLowerCase() || "",
            room: $("device-room")?.value || "",
            type: $("device-type")?.value || "unknown",
        };

        try {
            const result = await createDevice(device);
            form.reset();
            idEdited = false;
            showNotice(`${result.device?.name || device.name} eklendi.`);
            window.dispatchEvent(new CustomEvent("devices:refresh"));
        } catch (error) {
            showNotice(error.message || "Cihaz eklenemedi.", "error");
        } finally {
            if (submitButton) submitButton.disabled = false;
        }
    });
}
