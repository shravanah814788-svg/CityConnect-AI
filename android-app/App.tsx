import React, { useEffect, useState } from "react";
import { SafeAreaView, StatusBar, StyleSheet, Text, TouchableOpacity, View } from "react-native";
import { apiRequest, clearSession, getToken, openLiveWebSocket } from "./src/services/api";
import { sendLocalStopNotification } from "./src/services/notifications";
import { stopBackgroundStopTracking } from "./src/services/locationTask";
import { speakAlert, speakBilingualParts, SpokenPart } from "./src/services/voice";
import { BlindStopModeScreen } from "./src/screens/BlindStopModeScreen";
import { LoginScreen } from "./src/screens/LoginScreen";
import { MapTrackingScreen } from "./src/screens/MapTrackingScreen";
import { SettingsScreen } from "./src/screens/SettingsScreen";
import { StopAlertScreen } from "./src/screens/StopAlertScreen";
import { LanguageCode, StopAlertJourney, UserProfile } from "./src/types";

type TabKey = "alerts" | "blind" | "map" | "settings";

export default function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [tab, setTab] = useState<TabKey>("alerts");
  const [activeJourney, setActiveJourney] = useState<StopAlertJourney | null>(null);

  useEffect(() => {
    getToken()
      .then(async (tok) => {
        if (!tok) return;
        const me = await apiRequest<UserProfile>("/api/auth/me");
        setUser(me);
        if (me.role === "visually_impaired") setTab("blind");
        const act = await apiRequest<{ active: boolean; journey: StopAlertJourney | null }>("/api/stop-alerts/journeys/active");
        if (act.active && act.journey) setActiveJourney(act.journey);
      })
      .catch(() => {})
      .finally(() => setCheckingAuth(false));
  }, []);

  useEffect(() => {
    if (!user) return;
    let ws: WebSocket | null = null;
    openLiveWebSocket((evt) => {
      if (evt.event === "stop_alert_triggered") {
        const title = String(evt.title || "Stop Alert");
        const message = String(evt.message || "");
        const spoken = String(evt.spoken_text || message);
        const lang = (evt.language === "kn" || evt.language === "en" || evt.language === "kn+en" ? evt.language : "kn+en") as LanguageCode;
        const parts = Array.isArray(evt.spoken_parts) ? (evt.spoken_parts as SpokenPart[]) : null;
        sendLocalStopNotification(title, message, evt);
        if (!evt.voice_muted) {
          if (parts && parts.length) {
            speakBilingualParts(parts);
          } else {
            speakAlert(spoken, lang);
          }
        }
        apiRequest<{ active: boolean; journey: StopAlertJourney | null }>("/api/stop-alerts/journeys/active")
          .then((d) => setActiveJourney(d.active ? d.journey : null))
          .catch(() => {});
      }
    }).then((sock) => { ws = sock; });

    return () => { if (ws) ws.close(); };
  }, [user]);

  const handleSignOut = async () => {
    await stopBackgroundStopTracking();
    await clearSession();
    setActiveJourney(null);
    setUser(null);
  };

  if (checkingAuth) {
    return (
      <SafeAreaView style={styles.root}>
        <View style={{ flex: 1, justifyContent: "center", alignItems: "center" }}>
          <Text style={{ color: "#eef3ff", fontSize: 18, fontWeight: "700" }}>Loading CityConnect AI...</Text>
        </View>
      </SafeAreaView>
    );
  }

  if (!user) {
    return (
      <SafeAreaView style={styles.root}>
        <StatusBar barStyle="light-content" />
        <LoginScreen
          onLoginSuccess={(u) => {
            setUser(u);
            if (u.role === "visually_impaired") setTab("blind");
          }}
        />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.root}>
      <StatusBar barStyle="light-content" />
      <View style={styles.header}>
        <Text style={styles.headerTitle}>CityConnect AI</Text>
        <Text style={styles.headerSub}>{user.full_name} ({user.role})</Text>
      </View>

      <View style={{ flex: 1 }}>
        {tab === "alerts" && <StopAlertScreen activeJourney={activeJourney} onJourneyChanged={setActiveJourney} />}
        {tab === "blind" && <BlindStopModeScreen activeJourney={activeJourney} />}
        {tab === "map" && <MapTrackingScreen activeJourney={activeJourney} />}
        {tab === "settings" && <SettingsScreen onSignOut={handleSignOut} />}
      </View>

      <View style={styles.tabBar}>
        {([
          ["alerts", "Stop Alert"],
          ["blind", "Blind Mode"],
          ["map", "Live Map"],
          ["settings", "Settings"],
        ] as Array<[TabKey, string]>).map(([key, label]) => (
          <TouchableOpacity
            key={key}
            style={[styles.tabBtn, tab === key && styles.tabBtnActive]}
            onPress={() => setTab(key)}
            accessibilityRole="tab"
            accessibilityState={{ selected: tab === key }}
          >
            <Text style={[styles.tabText, tab === key && { color: "#fff" }]}>{label}</Text>
          </TouchableOpacity>
        ))}
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: "#070b19" },
  header: { paddingHorizontal: 16, paddingVertical: 12, borderBottomWidth: 1, borderColor: "rgba(125,152,255,0.2)", backgroundColor: "#0d142b" },
  headerTitle: { color: "#eef3ff", fontSize: 18, fontWeight: "800" },
  headerSub: { color: "#9aa9d0", fontSize: 12 },
  tabBar: { flexDirection: "row", borderTopWidth: 1, borderColor: "rgba(125,152,255,0.2)", backgroundColor: "#0d142b" },
  tabBtn: { flex: 1, paddingVertical: 14, alignItems: "center" },
  tabBtnActive: { borderTopWidth: 3, borderTopColor: "#4f7cff", backgroundColor: "rgba(79,124,255,0.14)" },
  tabText: { color: "#9aa9d0", fontSize: 13, fontWeight: "700" },
});
