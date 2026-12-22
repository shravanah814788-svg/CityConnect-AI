import AsyncStorage from "@react-native-async-storage/async-storage";
import * as Speech from "expo-speech";
import { LanguageCode } from "../types";

const KEY_VOICE_MUTED = "@cc_voice_muted";
const KEY_VOICE_RATE = "@cc_voice_rate";
const KEY_VOICE_VOLUME = "@cc_voice_volume";
const KEY_VOICE_LANG = "@cc_voice_lang";

export interface SpokenPart {
  lang: string;
  text: string;
}

let lastAnnouncement = "";
let lastSpokenParts: SpokenPart[] | null = null;

export interface VoiceSettings {
  muted: boolean;
  rate: number;
  volume: number;
  language: LanguageCode;
}

export async function getVoiceSettings(): Promise<VoiceSettings> {
  const [m, r, v, l] = await Promise.all([
    AsyncStorage.getItem(KEY_VOICE_MUTED),
    AsyncStorage.getItem(KEY_VOICE_RATE),
    AsyncStorage.getItem(KEY_VOICE_VOLUME),
    AsyncStorage.getItem(KEY_VOICE_LANG),
  ]);
  const language: LanguageCode = l === "kn" || l === "en" || l === "kn+en" ? l : "kn+en";
  return {
    muted: m === "true",
    rate: r ? parseFloat(r) : 1.0,
    volume: v ? parseFloat(v) : 1.0,
    language,
  };
}

export async function saveVoiceSettings(patch: Partial<VoiceSettings>): Promise<VoiceSettings> {
  if (typeof patch.muted === "boolean") await AsyncStorage.setItem(KEY_VOICE_MUTED, String(patch.muted));
  if (typeof patch.rate === "number") await AsyncStorage.setItem(KEY_VOICE_RATE, String(patch.rate));
  if (typeof patch.volume === "number") await AsyncStorage.setItem(KEY_VOICE_VOLUME, String(patch.volume));
  if (patch.language) await AsyncStorage.setItem(KEY_VOICE_LANG, patch.language);
  if (patch.muted) Speech.stop();
  return getVoiceSettings();
}

function speakSingle(text: string, langTag: string, rate: number, volume: number): Promise<void> {
  return new Promise((resolve) => {
    Speech.speak(text, {
      language: langTag,
      rate,
      volume,
      pitch: 1.0,
      onDone: () => resolve(),
      onError: () => resolve(),
      onStopped: () => resolve(),
    });
  });
}

export async function speakBilingualParts(parts: SpokenPart[], force = false): Promise<void> {
  if (!parts.length) return;
  lastSpokenParts = parts;
  lastAnnouncement = parts.map((p) => p.text).join(" | ");
  const cfg = await getVoiceSettings();
  if (cfg.muted && !force) return;

  await Speech.stop();
  for (const part of parts) {
    if (part.text) {
      await speakSingle(part.text, part.lang || "en-IN", cfg.rate, cfg.volume);
    }
  }
}

export async function speakAlert(text: string, overrideLang?: LanguageCode, force = false): Promise<void> {
  if (!text) return;
  lastAnnouncement = text;
  lastSpokenParts = null;
  const cfg = await getVoiceSettings();
  if (cfg.muted && !force) return;

  const langMode = overrideLang || cfg.language;
  if (langMode === "kn+en" && text.includes("|")) {
    const [knText, enText] = text.split("|").map((s) => s.trim());
    await speakBilingualParts(
      [
        { lang: "kn-IN", text: knText },
        { lang: "en-IN", text: enText },
      ],
      force
    );
    return;
  }

  const langTag = langMode === "kn" ? "kn-IN" : "en-IN";
  await Speech.stop();
  await speakSingle(text, langTag, cfg.rate, cfg.volume);
}

export async function repeatLastAnnouncement(): Promise<string> {
  if (lastSpokenParts && lastSpokenParts.length) {
    await speakBilingualParts(lastSpokenParts, true);
  } else if (lastAnnouncement) {
    await speakAlert(lastAnnouncement, undefined, true);
  }
  return lastAnnouncement;
}

export function getLastAnnouncement(): string {
  return lastAnnouncement;
}
