// Accessible Voice Engine (Web Speech API STT + TTS) for English & Kannada
(function () {
  function getLanguageCode() {
    const lang = localStorage.getItem("cc_lang") || "en";
    return lang === "kn" ? "kn-IN" : "en-IN";
  }

  let lastSpokenText = "";
  let lastSpokenParts = null;

  function isMuted() {
    return localStorage.getItem("cc_voice_muted") === "true";
  }

  function setMuted(muted) {
    localStorage.setItem("cc_voice_muted", String(Boolean(muted)));
    if (muted) stopSpeaking();
  }

  function getVolume() {
    const v = parseFloat(localStorage.getItem("cc_voice_volume") || "1.0");
    return Number.isFinite(v) ? Math.min(1.0, Math.max(0.0, v)) : 1.0;
  }

  function setVolume(vol) {
    const clamped = Math.min(1.0, Math.max(0.0, Number(vol)));
    localStorage.setItem("cc_voice_volume", String(clamped));
  }

  function _buildUtterance(text, langTag) {
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = langTag || getLanguageCode();
    utter.rate = parseFloat(localStorage.getItem("cc_voice_rate") || "1.0");
    utter.volume = getVolume();
    utter.pitch = 1.0;
    const voices = window.speechSynthesis.getVoices();
    const prefix = utter.lang.split("-")[0];
    const match = voices.find((v) => v.lang.toLowerCase().startsWith(utter.lang.toLowerCase()))
      || voices.find((v) => v.lang.toLowerCase().startsWith(prefix));
    if (match) utter.voice = match;
    return utter;
  }

  function speak(text, overrideLang = null, force = false) {
    if (!text) return;
    lastSpokenText = text;
    lastSpokenParts = null;
    if ((isMuted() && !force) || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(_buildUtterance(text, overrideLang));
  }

  function speakBilingual(parts, force = false) {
    if (!Array.isArray(parts) || !parts.length) return;
    lastSpokenParts = parts;
    lastSpokenText = parts.map((p) => p.text).join(" | ");
    if ((isMuted() && !force) || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    parts.forEach((part) => {
      if (part && part.text) {
        window.speechSynthesis.speak(_buildUtterance(part.text, part.lang || "en-IN"));
      }
    });
  }

  function repeatLast() {
    if (lastSpokenParts && lastSpokenParts.length) {
      speakBilingual(lastSpokenParts, true);
    } else if (lastSpokenText) {
      speak(lastSpokenText, null, true);
    }
    return lastSpokenText;
  }

  function stopSpeaking() {
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }

  function listenOnce({ lang = null, onResult, onError, onEnd } = {}) {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      if (onError) onError("Speech recognition is not supported in this browser. Please use Chrome/Edge or type your command.");
      return null;
    }
    const rec = new SR();
    rec.lang = lang || getLanguageCode();
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (event) => {
      const transcript = event.results[0] && event.results[0][0] ? event.results[0][0].transcript : "";
      if (onResult) onResult(transcript);
    };
    rec.onerror = (event) => {
      if (onError) onError(event.error || "Voice recognition error");
    };
    rec.onend = () => {
      if (onEnd) onEnd();
    };
    rec.start();
    return rec;
  }

  function parseVoiceCommand(rawText) {
    const text = String(rawText || "").trim().toLowerCase();
    if (!text) return { intent: "unknown", query: "" };

    if (text.includes("where am i") || text.includes("my location") || text.includes("ಎಲ್ಲಿದ್ದೇನೆ") || text.includes("ಸ್ಥಳ")) {
      return { intent: "where_am_i" };
    }
    if (text.includes("bus stop") || text.includes("nearest bus") || text.includes("ಬಸ್ ನಿಲ್ದಾಣ")) {
      return { intent: "nearest_bus_stop" };
    }
    if (text.includes("hospital") || text.includes("ಆಸ್ಪತ್ರೆ")) {
      return { intent: "nearest_hospital" };
    }
    if (text.includes("emergency") || text.includes("sos") || text.includes("call emergency") || text.includes("ತುರ್ತು")) {
      return { intent: "emergency_sos" };
    }
    if (text.includes("repeat") || text.includes("ಪುನರಾವರ್ತಿಸಿ") || text.includes("ಮತ್ತೆ ಹೇಳು")) {
      return { intent: "repeat_direction" };
    }
    if (text.includes("stop navigation") || text.includes("cancel navigation") || text.includes("ನಿಲ್ಲಿಸಿ")) {
      return { intent: "stop_navigation" };
    }
    if (text.includes("start navigation") || text.includes("ಪ್ರಾರಂಭಿಸಿ")) {
      return { intent: "start_navigation" };
    }
    if (text.includes("take me to") || text.includes("navigate to") || text.includes("directions to") || text.includes("ಗೆ ಕರೆದೊಯ್ಯಿರಿ") || text.includes("railway")) {
      const cleaned = text
        .replace("take me to", "")
        .replace("navigate to", "")
        .replace("directions to", "")
        .replace("the ", "")
        .trim();
      return { intent: "navigate_to", destination: cleaned || text };
    }
    return { intent: "navigate_to", destination: text };
  }

  window.CCVoice = {
    speak,
    speakBilingual,
    repeatLast,
    stopSpeaking,
    isMuted,
    setMuted,
    getVolume,
    setVolume,
    listenOnce,
    parseVoiceCommand,
    getLanguageCode,
  };
})();
