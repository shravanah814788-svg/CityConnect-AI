import React, { useEffect, useState } from "react";
import { Alert, ScrollView, StyleSheet, Switch, Text, TextInput, TouchableOpacity, View } from "react-native";
import * as Location from "expo-location";
import * as Notifications from "expo-notifications";
import { apiRequest } from "../services/api";
import { getVoiceSettings, saveVoiceSettings, speakAlert } from "../services/voice";
import { LanguageCode } from "../types";

interface Props {
  onSignOut: () => void;
}

export const SettingsScreen: React.FC<Props> = ({ onSignOut }) => {
  const [lang, setLang] = useState<LanguageCode>("kn+en");
  const [muted, setMuted] = useState(false);
  const [volume, setVolume] = useState(1.0);
  const [rate, setRate] = useState(1.0);
  const [permSummary, setPermSummary] = useState("Checking...");
  const [tcName, setTcName] = useState("");
  const [tcPhone, setTcPhone] = useState("");
  const [contacts, setContacts] = useState<Array<{ id: number; name: string; phone: string }>>([]);

  const refreshState = async () => {
    const vs = await getVoiceSettings();
    setLang(vs.language);
    setMuted(vs.muted);
    setVolume(vs.volume);
    setRate(vs.rate);

    const [fg, bg, notif] = await Promise.all([
      Location.getForegroundPermissionsAsync(),
      Location.getBackgroundPermissionsAsync(),
      Notifications.getPermissionsAsync(),
    ]);
    setPermSummary(`Foreground GPS: ${fg.status} | Background GPS: ${bg.status} | Notifications: ${notif.status}`);

    try {
      const list = await apiRequest<Array<{ id: number; name: string; phone: string }>>("/api/auth/trusted-contacts");
      setContacts(list);
    } catch {}
  };

  useEffect(() => { refreshState(); }, []);

  const addTrustedContact = async () => {
    if (!tcName.trim() || !tcPhone.trim()) return;
    try {
      await apiRequest("/api/auth/trusted-contacts", {
        method: "POST",
        body: JSON.stringify({ name: tcName.trim(), phone: tcPhone.trim(), relationship: "Family" }),
      });
      setTcName("");
      setTcPhone("");
      await refreshState();
    } catch (err) {
      Alert.alert("Error", err instanceof Error ? err.message : "Could not add contact");
    }
  };

  return (
    <ScrollView style={styles.container} contentContainerStyle={{ paddingBottom: 32 }}>
      <View style={styles.card}>
        <Text style={styles.title}>Voice &amp; Language Settings</Text>
        <View style={styles.row}>
          <Text style={styles.label}>Voice Language</Text>
          <View style={{ flexDirection: "row", gap: 6 }}>
            {(["kn+en", "kn", "en"] as LanguageCode[]).map((code) => (
              <TouchableOpacity
                key={code}
                style={[styles.smallBtn, lang === code && { backgroundColor: "#4f7cff" }]}
                onPress={async () => {
                  setLang(code);
                  await saveVoiceSettings({ language: code });
                }}
              >
                <Text style={[styles.smallBtnText, { fontSize: 12 }]}>
                  {code === "kn+en" ? "ಕನ್ನಡ+EN" : code === "kn" ? "ಕನ್ನಡ" : "EN"}
                </Text>
              </TouchableOpacity>
            ))}
          </View>
        </View>
        <View style={styles.row}>
          <Text style={styles.label}>Mute Voice Alerts</Text>
          <Switch
            value={muted}
            onValueChange={async (v) => {
              setMuted(v);
              await saveVoiceSettings({ muted: v });
            }}
          />
        </View>
        <View style={styles.row}>
          <Text style={styles.label}>Volume: {Math.round(volume * 100)}%</Text>
          <View style={{ flexDirection: "row", gap: 8 }}>
            <TouchableOpacity style={styles.smallBtn} onPress={async () => { const v = Math.max(0.2, +(volume - 0.2).toFixed(1)); setVolume(v); await saveVoiceSettings({ volume: v }); }}>
              <Text style={styles.smallBtnText}>-</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.smallBtn} onPress={async () => { const v = Math.min(1.0, +(volume + 0.2).toFixed(1)); setVolume(v); await saveVoiceSettings({ volume: v }); }}>
              <Text style={styles.smallBtnText}>+</Text>
            </TouchableOpacity>
          </View>
        </View>
        <View style={styles.row}>
          <Text style={styles.label}>Speech Rate: {rate.toFixed(1)}x</Text>
          <View style={{ flexDirection: "row", gap: 8 }}>
            <TouchableOpacity style={styles.smallBtn} onPress={async () => { const r = Math.max(0.6, +(rate - 0.1).toFixed(1)); setRate(r); await saveVoiceSettings({ rate: r }); }}>
              <Text style={styles.smallBtnText}>-</Text>
            </TouchableOpacity>
            <TouchableOpacity style={styles.smallBtn} onPress={async () => { const r = Math.min(1.6, +(rate + 0.1).toFixed(1)); setRate(r); await saveVoiceSettings({ rate: r }); }}>
              <Text style={styles.smallBtnText}>+</Text>
            </TouchableOpacity>
          </View>
        </View>
        <TouchableOpacity
          style={[styles.btn, { marginTop: 10 }]}
          onPress={() =>
            speakAlert(
              lang === "kn+en"
                ? "ನಿಮ್ಮ ಬಸ್ ನಿಲ್ದಾಣ ಹತ್ತಿರ ಬರುತ್ತಿದೆ. | Your bus stop is approaching. Please get ready to exit."
                : lang === "kn"
                ? "ನಿಮ್ಮ ಬಸ್ ನಿಲ್ದಾಣ ಹತ್ತಿರ ಬರುತ್ತಿದೆ."
                : "Your bus stop is approaching. Please get ready to exit.",
              lang,
              true
            )
          }
        >
          <Text style={styles.btnText}>Test Voice Announcement</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.card}>
        <Text style={styles.title}>Android Permissions Status</Text>
        <Text style={styles.muted}>{permSummary}</Text>
      </View>

      <View style={styles.card}>
        <Text style={styles.title}>Trusted Emergency Contacts</Text>
        <TextInput style={styles.input} value={tcName} onChangeText={setTcName} placeholder="Contact Name" placeholderTextColor="#64748b" />
        <TextInput style={styles.input} value={tcPhone} onChangeText={setTcPhone} placeholder="+91 98XXXXXXXX" placeholderTextColor="#64748b" keyboardType="phone-pad" />
        <TouchableOpacity style={styles.btn} onPress={addTrustedContact}>
          <Text style={styles.btnText}>Add Trusted Contact</Text>
        </TouchableOpacity>
        {contacts.map((c) => (
          <Text key={c.id} style={styles.muted}>• {c.name}: {c.phone}</Text>
        ))}
      </View>

      <TouchableOpacity style={[styles.btn, { backgroundColor: "#ef4444" }]} onPress={onSignOut}>
        <Text style={styles.btnText}>Sign Out</Text>
      </TouchableOpacity>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#070b19", padding: 16 },
  card: { backgroundColor: "#111936", borderRadius: 16, padding: 16, borderWidth: 1, borderColor: "rgba(125,152,255,0.22)", marginBottom: 16 },
  title: { color: "#eef3ff", fontSize: 17, fontWeight: "800", marginBottom: 10 },
  row: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingVertical: 8 },
  label: { color: "#eef3ff", fontSize: 14 },
  muted: { color: "#9aa9d0", fontSize: 13, marginTop: 6 },
  smallBtn: { backgroundColor: "#1e293b", paddingHorizontal: 14, paddingVertical: 6, borderRadius: 8 },
  smallBtnText: { color: "#fff", fontWeight: "700", fontSize: 16 },
  input: { backgroundColor: "#070b19", borderRadius: 10, padding: 11, color: "#fff", borderWidth: 1, borderColor: "rgba(125,152,255,0.25)", marginBottom: 10 },
  btn: { backgroundColor: "#4f7cff", borderRadius: 12, padding: 14, alignItems: "center" },
  btnText: { color: "#fff", fontWeight: "700" },
});
