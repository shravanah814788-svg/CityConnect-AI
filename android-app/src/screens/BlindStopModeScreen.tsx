import React, { useEffect, useState } from "react";
import { Linking, ScrollView, StyleSheet, Text, TouchableOpacity, View } from "react-native";
import * as Location from "expo-location";
import { apiRequest } from "../services/api";
import { repeatLastAnnouncement, saveVoiceSettings, speakAlert } from "../services/voice";
import { LanguageCode, StopAlertJourney } from "../types";

interface Props {
  activeJourney: StopAlertJourney | null;
}

export const BlindStopModeScreen: React.FC<Props> = ({ activeJourney }) => {
  const [statusBanner, setStatusBanner] = useState(
    "Blind Person Stop Alert Mode ready. Ordinary GPS cannot detect potholes or traffic signals."
  );
  const [lang, setLang] = useState<LanguageCode>("kn+en");
  const [muted, setMuted] = useState(false);

  const announce = async (msg: string, overrideLang?: LanguageCode) => {
    setStatusBanner(msg);
    await speakAlert(msg, overrideLang || lang, true);
  };

  useEffect(() => {
    if (activeJourney && activeJourney.status === "active") {
      const dist = activeJourney.last_distance_m != null ? `${Math.round(activeJourney.last_distance_m)} meters` : "calculating";
      setStatusBanner(`Tracking to ${activeJourney.destination_name}. Distance: ${dist}.`);
    }
  }, [activeJourney]);

  const announceGpsStatus = async () => {
    try {
      const fg = await Location.getForegroundPermissionsAsync();
      if (fg.status !== "granted") {
        await announce("GPS permission is not granted. Please allow location access in settings.");
        return;
      }
      const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High });
      const distMsg = activeJourney
        ? `Distance to ${activeJourney.destination_name} is ${Math.round(activeJourney.last_distance_m || 0)} meters.`
        : "No stop alert journey is active.";
      await announce(
        `GPS signal active. Accuracy ${Math.round(pos.coords.accuracy || 0)} meters. ${distMsg}`
      );
    } catch {
      await announce("GPS signal lost or unavailable. Pause in a safe area.");
    }
  };

  const triggerSOS = async () => {
    try {
      const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High });
      const res = await apiRequest<{ request: { id: number } }>("/api/ambulances/emergency-requests", {
        method: "POST",
        body: JSON.stringify({
          pickup_lat: pos.coords.latitude,
          pickup_lng: pos.coords.longitude,
          location_source: "gps",
          emergency_type: "blind_sos",
          notes: "Triggered from Android Blind Person Stop Mode",
          consent_share_location: true,
          notify_trusted_contacts: true,
        }),
      });
      await announce(
        `Emergency SOS request ${res.request.id} submitted. Pending driver confirmation. Opening phone dialer for 112.`
      );
    } catch {
      await announce("Could not reach server. Dialing emergency number 112 directly.");
    }
    Linking.openURL("tel:112");
  };

  const toggleLanguage = async () => {
    const order: LanguageCode[] = ["kn+en", "kn", "en"];
    const next = order[(order.indexOf(lang) + 1) % order.length];
    setLang(next);
    await saveVoiceSettings({ language: next });
    await announce(
      next === "kn+en"
        ? "ಕನ್ನಡ ಮತ್ತು ಇಂಗ್ಲಿಷ್ ಧ್ವನಿ ಸಕ್ರಿಯವಾಗಿದೆ. | Kannada and English voice alerts active."
        : next === "kn"
        ? "ಕನ್ನಡ ಧ್ವನಿ ಮಾರ್ಗದರ್ಶನ ಸಕ್ರಿಯವಾಗಿದೆ."
        : "English voice alerts selected.",
      next
    );
  };

  const toggleMute = async () => {
    const next = !muted;
    setMuted(next);
    await saveVoiceSettings({ muted: next });
    setStatusBanner(next ? "Voice announcements muted." : "Voice announcements active.");
  };

  return (
    <ScrollView style={styles.container} contentContainerStyle={{ paddingBottom: 36 }}>
      <View
        style={styles.banner}
        accessible
        accessibilityLiveRegion="assertive"
        accessibilityLabel={statusBanner}
      >
        <Text style={styles.bannerText}>{statusBanner}</Text>
      </View>

      <TouchableOpacity
        style={[styles.bigBtn, { backgroundColor: "#38bdf8" }]}
        onPress={() => repeatLastAnnouncement()}
        accessibilityRole="button"
        accessibilityLabel="Repeat last spoken announcement"
      >
        <Text style={styles.bigBtnText}>REPEAT LAST ANNOUNCEMENT</Text>
      </TouchableOpacity>

      <TouchableOpacity
        style={[styles.bigBtn, { backgroundColor: "#4f7cff" }]}
        onPress={announceGpsStatus}
        accessibilityRole="button"
        accessibilityLabel="Check and announce current GPS tracking status"
      >
        <Text style={styles.bigBtnText}>ANNOUNCE GPS &amp; STOP DISTANCE</Text>
      </TouchableOpacity>

      <TouchableOpacity
        style={[styles.bigBtn, { backgroundColor: "#facc15" }]}
        onPress={toggleLanguage}
        accessibilityRole="button"
        accessibilityLabel="Switch voice language between English and Kannada"
      >
        <Text style={[styles.bigBtnText, { color: "#000" }]}>
          LANGUAGE: {lang === "kn+en" ? "ಕನ್ನಡ + ENGLISH" : lang === "kn" ? "ಕನ್ನಡ ONLY" : "ENGLISH ONLY"}
        </Text>
      </TouchableOpacity>

      <TouchableOpacity
        style={[styles.bigBtn, { backgroundColor: "#334155" }]}
        onPress={toggleMute}
        accessibilityRole="button"
        accessibilityLabel={muted ? "Unmute voice announcements" : "Mute voice announcements"}
      >
        <Text style={styles.bigBtnText}>{muted ? "UNMUTE VOICE" : "MUTE VOICE"}</Text>
      </TouchableOpacity>

      <TouchableOpacity
        style={[styles.bigBtn, { backgroundColor: "#ef4444" }]}
        onPress={triggerSOS}
        accessibilityRole="button"
        accessibilityLabel="One touch emergency SOS and call 112"
      >
        <Text style={styles.bigBtnText}>ONE-TOUCH EMERGENCY SOS (112)</Text>
      </TouchableOpacity>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#000000", padding: 16 },
  banner: {
    borderWidth: 3,
    borderColor: "#facc15",
    borderRadius: 16,
    padding: 20,
    marginBottom: 18,
    backgroundColor: "#0f172a",
  },
  bannerText: { color: "#ffffff", fontSize: 20, fontWeight: "800", lineHeight: 28 },
  bigBtn: {
    minHeight: 82,
    borderRadius: 16,
    justifyContent: "center",
    alignItems: "center",
    padding: 18,
    marginBottom: 14,
  },
  bigBtnText: { color: "#ffffff", fontSize: 19, fontWeight: "900", textAlign: "center" },
});
