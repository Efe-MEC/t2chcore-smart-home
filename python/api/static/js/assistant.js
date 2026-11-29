import { sendAIMessage, getAIHealth } from "./api.js";
import { showNotice } from "./ui.js";

const MAX_HISTORY = 20;

let initialized = false;
let conversationHistory = [];
let isSending = false;

export async function initializeAssistant() {
    if (initialized) return;

    const form = document.querySelector("#ai-chat-form");
    const input = document.querySelector("#ai-message-input");
    const messages = document.querySelector("#chat-messages");
    const sendButton = document.querySelector("#ai-send-button");
    const micButton = document.querySelector("#ai-mic-button");
    const voiceToggle = document.querySelector("#ai-voice-toggle");
    const voiceStatus = document.querySelector("#ai-voice-status");
    const aiStatus = document.querySelector("#ai-status");
    const suggestions = document.querySelector("#suggestions");

    if (!form || !input || !messages) {
        console.error("Asistan başlatılamadı: HTML elemanları bulunamadı.");
        return;
    }

    initialized = true;

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const canSpeak = "speechSynthesis" in window;

    let recognition = null;
    let isListening = false;
    let voiceEnabled = canSpeak;

    function setVoiceStatus(message, isError = false) {
        if (!voiceStatus) return;
        voiceStatus.textContent = message;
        voiceStatus.hidden = !message;
        voiceStatus.classList.toggle("is-error", isError);
    }

    function updateMicButton() {
        if (!micButton) return;
        const label = isListening ? "Dinlemeyi durdur" : "Sesli komut";
        micButton.setAttribute("aria-pressed", String(isListening));
        micButton.setAttribute("aria-label", label);
        micButton.title = label;
        micButton.classList.toggle("is-listening", isListening);
    }

    function updateVoiceButton() {
        if (!voiceToggle) return;
        const label = voiceEnabled ? "Sesli yanıt açık" : "Sesli yanıt kapalı";
        voiceToggle.setAttribute("aria-pressed", String(voiceEnabled));
        voiceToggle.setAttribute("aria-label", label);
        voiceToggle.title = label;
    }

    function speakAnswer(text) {
        if (!voiceEnabled || !canSpeak) return;
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = "tr-TR";
        window.speechSynthesis.speak(utterance);
    }

    function appendMessage(role, text, extraClass = "") {
        const message = document.createElement("div");
        message.className = `msg ${role}${extraClass ? ` ${extraClass}` : ""}`;
        const body = document.createElement("p");
        body.textContent = text;
        message.append(body);
        messages.append(message);
        messages.scrollTop = messages.scrollHeight;
        return message;
    }

    function setSending(sending) {
        isSending = sending;
        input.disabled = sending;
        if (sendButton) {
            sendButton.disabled = sending;
            sendButton.setAttribute("aria-busy", String(sending));
            sendButton.textContent = sending ? "Yanıt bekleniyor…" : "Gönder";
        }
    }

    async function updateAIStatus() {
        if (!aiStatus) return;
        try {
            const result = await getAIHealth();
            const ready = result?.status === "ok";
            aiStatus.dataset.level = ready ? "ok" : "warn";
            aiStatus.textContent = ready ? "Model hazır" : "Model hazır değil";
        } catch {
            aiStatus.dataset.level = "alarm";
            aiStatus.textContent = "Model kapalı";
        }
    }

    async function handleSubmit(event) {
        event.preventDefault();
        if (isSending) return;

        const message = input.value.trim();
        if (!message) {
            input.focus();
            return;
        }

        appendMessage("user", message);
        input.value = "";
        setSending(true);

        const pending = appendMessage("assistant", "Düşünüyorum…", "is-pending");

        try {
            const response = await sendAIMessage({ message, history: conversationHistory });
            const answer = typeof response?.answer === "string" && response.answer.trim()
                ? response.answer.trim()
                : "Asistandan boş bir yanıt geldi.";

            pending.classList.remove("is-pending");
            pending.querySelector("p").textContent = answer;

            conversationHistory.push(
                { role: "user", content: message },
                { role: "assistant", content: answer },
            );
            conversationHistory = conversationHistory.slice(-MAX_HISTORY);

            if (response?.action === "device_command" || response?.action === "scene") {
                window.dispatchEvent(new CustomEvent("devices:refresh"));
            }

            speakAnswer(answer);
        } catch (error) {
            console.error("AI mesaj isteği başarısız:", error);
            pending.classList.remove("is-pending");
            pending.classList.add("is-error");
            pending.querySelector("p").textContent =
                "Mesaj gönderilemedi. API ve yerel model bağlantısını kontrol et.";
            showNotice("Asistan yanıt veremedi.", "error");
        } finally {
            setSending(false);
            input.focus();
        }
    }

    form.addEventListener("submit", handleSubmit);

    // Enter sends, Shift+Enter adds a new line.
    input.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
            event.preventDefault();
            form.requestSubmit();
        }
    });

    suggestions?.addEventListener("click", (event) => {
        const button = event.target.closest(".suggestion");
        if (!button || isSending) return;
        input.value = button.textContent.trim();
        form.requestSubmit();
    });

    if (SpeechRecognition) {
        recognition = new SpeechRecognition();
        recognition.lang = "tr-TR";
        recognition.continuous = false;
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;

        recognition.onstart = () => {
            isListening = true;
            updateMicButton();
            setVoiceStatus("Dinliyorum. Türkçe konuşabilirsin.");
        };

        recognition.onresult = (event) => {
            const transcript = event.results?.[0]?.[0]?.transcript?.trim();
            if (!transcript) {
                setVoiceStatus("Konuşma algılanamadı. Tekrar dene.", true);
                return;
            }
            input.value = transcript;
            setVoiceStatus(`Algılanan: ${transcript}`);
            form.requestSubmit();
        };

        recognition.onerror = (event) => {
            const messagesByError = {
                "not-allowed": "Mikrofon izni verilmedi. Tarayıcı izinlerini kontrol et.",
                "service-not-allowed": "Tarayıcı ses tanıma servisine izin vermiyor.",
                "no-speech": "Ses algılanmadı. Tekrar dene.",
                "audio-capture": "Mikrofon bulunamadı.",
                network: "Ses tanıma için internet bağlantısı gerekiyor.",
                "language-not-supported": "Tarayıcı Türkçe ses tanımayı desteklemiyor.",
            };
            setVoiceStatus(messagesByError[event.error] || `Ses tanıma hatası: ${event.error}`, true);
        };

        recognition.onend = () => {
            isListening = false;
            updateMicButton();
        };

        micButton?.addEventListener("click", () => {
            if (isSending) return;
            if (isListening) {
                recognition.stop();
                return;
            }
            if (!window.isSecureContext) {
                setVoiceStatus("Mikrofon için tarayıcı HTTPS veya localhost isteyebilir.", true);
            }
            try {
                recognition.start();
            } catch (error) {
                console.error("Mikrofon başlatılamadı:", error);
                setVoiceStatus("Mikrofon başlatılamadı. İzni ve bağlantıyı kontrol et.", true);
            }
        });
    } else if (micButton) {
        micButton.disabled = true;
        micButton.title = "Bu tarayıcı ses tanımayı desteklemiyor.";
    }

    if (voiceToggle) {
        if (!canSpeak) {
            voiceToggle.disabled = true;
        }
        voiceToggle.addEventListener("click", () => {
            voiceEnabled = !voiceEnabled;
            if (!voiceEnabled) window.speechSynthesis.cancel();
            updateVoiceButton();
        });
    }

    updateMicButton();
    updateVoiceButton();
    await updateAIStatus();
}
