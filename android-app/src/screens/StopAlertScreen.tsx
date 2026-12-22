import React, { useEffect, useState } from "react";
import {
  Alert,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { apiRequest } from "../services/api";
import { startBackgroundStopTracking, stopBackgroundStopTracking } from "../services/locationTask";
import { setupAndroidNotifications } from "../services/notifications";
import { repeatLastAnnouncement, speakAlert, speakBilingualParts } from "../services/voice";
import { BusRouteItem, LanguageCode, StopAlertJourney, StopAlertMode } from "../types";

interface Props {
  activeJourney: StopAlertJourney | null;
  onJourneyChanged: (j: StopAlertJourney | null) => void;
}

export const StopAlertScreen: React.FC<Props> = ({ activeJourney, onJourneyChanged }) => {
  const [mode, setMode] = useState<StopAlertMode>("bus_passenger");
  const [language, setLanguage] = useState<LanguageCode>("kn+en");
  const [routes, setRoutes] = useState<BusRouteItem[]>([]);
  const [selectedRouteId, setSelectedRouteId] = useState<number | null>(null);
  const [selectedStopId, setSelectedStopId] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [destName, setDestName] = useState("");
  const [destLat, setDestLat] = useState("");
  const [destLng, setDestLng] = useState("");
  const [th1000, setTh1000] = useState(false);
  const [th500, setTh500] = useState(true);
  const [th100, setTh100] = useState(true);
  const [consent, setConsent] = useState(false);
  const [smsConsent, setSmsConsent] = useState(true);

  useEffect(() => {
    apiRequest<BusRouteItem[]>("/api/buses/routes")
      .then((list) => {
        setRoutes(list);
        if (list.length) {
          setSelectedRouteId(list[0].id);
          if (list[0].stops.length) {
            const st = list[0].stops[0];
            setSelectedStopId(st.id);
            setDestName(st.name);
            setDestLat(String(st.latitude));
            setDestLng(String(st.longitude));
          }
        }
      })
      .catch(() => {});
  }, []);

  const currentRoute = routes.find((r) => r.id === selectedRouteId);

  const selectStop = (stopId: number) => {
    setSelectedStopId(stopId);
    const st = currentRoute?.stops.find((s) => s.id === stopId);
    if (st) {
      setDestName(st.name);
      setDestLat(String(st.latitude));
      setDestLng(String(st.longitude));
    }
  };

  const lookupDestination = async () => {
    if (!searchQuery.trim()) return;
    try {
      const res = await apiRequest<{ results: Array<{ formatted_address: string; latitude: number; longitude: number }> }>(
        `/api/maps/geocode?q=${encodeURIComponent(searchQuery.trim())}`
      );
      if (res.results && res.results.length) {
        const first = res.results[0];
        setDestName(first.formatted_address);
        setDestLat(String(first.latitude));
        setDestLng(String(first.longitude));
      } else {
        Alert.alert("Not Found", "No matching place found.");
      }
    } catch (err) {
      Alert.alert("Lookup Error", err instanceof Error ? err.message : "Failed");
    }
  };

  const handleStartJourney = async () => {
    if (!consent) {
      Alert.alert(
        "Location Permission Disclosure",
        "Please enable explicit GPS tracking consent. CityConnect AI tracks your location only while this Stop Alert journey is active, including in the background via an Android foreground notification."
      );
      return;
    }
    const latNum = parseFloat(destLat);
    const lngNum = parseFloat(destLng);
    if (!destName.trim() || !Number.isFinite(latNum) || !Number.isFinite(lngNum)) {
      Alert.alert("Destination Required", "Select a bus stop or search a valid destination.");
      return;
    }

    const thresholds: number[] = [];
    if (th1000) thresholds.push(1000);
    if (th500) thresholds.push(500);
    if (th100) thresholds.push(100);

    try {
      await setupAndroidNotifications();
      const res = await apiRequest<{ journey: StopAlertJourney }>("/api/stop-alerts/journeys", {
        method: "POST",
        body: JSON.stringify({
          mode,
          destination_name: destName.trim(),
          dest_lat: latNum,
          dest_lng: lngNum,
          route_id: mode === "bus_passenger" ? selectedRouteId : null,
          stop_id: mode === "bus_passenger" ? selectedStopId : null,
          thresholds_m: thresholds.length ? thresholds : [500, 100],
          consent_granted: true,
          trusted_contact_sms_consent: smsConsent,
          language,
        }),
      });
      const bg = await startBackgroundStopTracking(res.journey);
      onJourneyChanged(res.journey);
      if (language === "kn+en") {
        await speakBilingualParts([
          { lang: "kn-IN", text: `${res.journey.destination_name} ಗೆ ನಿಲ್ದಾಣ ಎಚ್ಚರಿಕೆ ಪ್ರಾರಂಭವಾಗಿದೆ.` },
          { lang: "en-IN", text: `Stop Alert started for ${res.journey.destination_name}. First alert at 500 meters.` },
        ]);
      } else {
        await speakAlert(
          language === "kn"
            ? `${res.journey.destination_name} ಗೆ ನಿಲ್ದಾಣ ಎಚ್ಚರಿಕೆ ಪ್ರಾರಂಭವಾಗಿದೆ.`
            : `Stop Alert started for ${res.journey.destination_name}. First alert at 500 meters.`,
          language
        );
      }
      if (!bg.backgroundActive) {
        Alert.alert(
          "Background Permission Note",
          "Foreground tracking is active. Grant 'Allow all the time' location permission in Android Settings for uninterrupted background stop alerts."
        );
      }
    } catch (err) {
      Alert.alert("Could Not Start", err instanceof Error ? err.message : "Error starting stop alert");
    }
  };

  const handleStopJourney = async () => {
    if (!activeJourney) return;
    await stopBackgroundStopTracking();
    try {
      await apiRequest(`/api/stop-alerts/journeys/${activeJourney.id}/stop`, { method: "POST" });
    } catch {}
    onJourneyChanged(null);
    await speakAlert(language === "kn" ? "ಪ್ರಯಾಣ ನಿಲ್ಲಿಸಲಾಗಿದೆ." : "Stop alert journey ended.", language);
  };

  return (
    <ScrollView style={styles.container} contentContainerStyle={{ paddingBottom: 32 }}>
      <View style={styles.card}>
        <Text style={styles.title}>Smart Person Stop Alert</Text>
        <Text style={styles.muted}>
          Tracks GPS after your consent and alerts you via Android notifications &amp; voice at 1 km, 500 m, 100 m, and arrival.
        </Text>

        {activeJourney && activeJourney.status === "active" ? (
          <View style={styles.activeBox}>
            <Text style={styles.activeTitle}>ACTIVE: {activeJourney.destination_name}</Text>
            <Text style={styles.muted}>
              Your Distance: {activeJourney.last_distance_m != null ? `${Math.round(activeJourney.last_distance_m)} m` : "Waiting GPS"}
            </Text>
            {activeJourney.mode === "bus_passenger" && (
              <Text style={styles.muted}>
                Bus Distance: {activeJourney.last_bus_distance_m != null ? `${Math.round(activeJourney.last_bus_distance_m)} m` : "Waiting driver GPS"}
              </Text>
            )}
            <Text style={styles.muted}>Stages triggered: {activeJourney.triggered_stages.join(", ") || "None yet"}</Text>
            <View style={{ flexDirection: "row", gap: 10, marginTop: 12 }}>
              <TouchableOpacity style={[styles.btn, { flex: 1, backgroundColor: "#38bdf8" }]} onPress={() => repeatLastAnnouncement()}>
                <Text style={styles.btnText}>Repeat Voice</Text>
              </TouchableOpacity>
              <TouchableOpacity style={[styles.btn, { flex: 1, backgroundColor: "#ef4444" }]} onPress={handleStopJourney}>
                <Text style={styles.btnText}>End Journey</Text>
              </TouchableOpacity>
            </View>
          </View>
        ) : null}
      </View>

      <View style={styles.card}>
        <Text style={styles.sectionTitle}>1. Mode &amp; Language</Text>
        <View style={styles.rowWrap}>
          {(["bus_passenger", "destination"] as StopAlertMode[]).map((m) => (
            <TouchableOpacity
              key={m}
              style={[styles.chip, mode === m && styles.chipActive]}
              onPress={() => setMode(m)}
            >
              <Text style={styles.chipText}>{m === "bus_passenger" ? "Bus Passenger Mode" : "Destination Alert"}</Text>
            </TouchableOpacity>
          ))}
          {(["kn+en", "kn", "en"] as LanguageCode[]).map((l) => (
            <TouchableOpacity
              key={l}
              style={[styles.chip, language === l && styles.chipActive]}
              onPress={() => setLanguage(l)}
            >
              <Text style={styles.chipText}>{l === "kn+en" ? "ಕನ್ನಡ + EN" : l === "kn" ? "ಕನ್ನಡ" : "English"}</Text>
            </TouchableOpacity>
          ))}
        </View>

        {mode === "bus_passenger" ? (
          <>
            <Text style={styles.sectionTitle}>2. Bus Route &amp; Stop</Text>
            <View style={styles.rowWrap}>
              {routes.map((r) => (
                <TouchableOpacity
                  key={r.id}
                  style={[styles.chip, selectedRouteId === r.id && styles.chipActive]}
                  onPress={() => {
                    setSelectedRouteId(r.id);
                    if (r.stops.length) selectStop(r.stops[0].id);
                  }}
                >
                  <Text style={styles.chipText}>{r.route_code}</Text>
                </TouchableOpacity>
              ))}
            </View>
            <View style={styles.rowWrap}>
              {(currentRoute?.stops || []).map((s) => (
                <TouchableOpacity
                  key={s.id}
                  style={[styles.chip, selectedStopId === s.id && styles.chipActive]}
                  onPress={() => selectStop(s.id)}
                >
                  <Text style={styles.chipText}>{s.stop_order}. {s.name}</Text>
                </TouchableOpacity>
              ))}
            </View>
          </>
        ) : (
          <>
            <Text style={styles.sectionTitle}>2. Search Destination</Text>
            <View style={{ flexDirection: "row", gap: 8 }}>
              <TextInput
                style={[styles.input, { flex: 1 }]}
                value={searchQuery}
                onChangeText={setSearchQuery}
                placeholder="Search landmark or stop"
                placeholderTextColor="#64748b"
              />
              <TouchableOpacity style={styles.btn} onPress={lookupDestination}>
                <Text style={styles.btnText}>Search</Text>
              </TouchableOpacity>
            </View>
          </>
        )}

        <Text style={styles.muted}>Selected: {destName || "None"} ({destLat}, {destLng})</Text>

        <Text style={styles.sectionTitle}>3. Alert Thresholds</Text>
        <View style={styles.switchRow}><Text style={styles.switchLabel}>1 km (1000 m)</Text><Switch value={th1000} onValueChange={setTh1000} /></View>
        <View style={styles.switchRow}><Text style={styles.switchLabel}>500 m</Text><Switch value={th500} onValueChange={setTh500} /></View>
        <View style={styles.switchRow}><Text style={styles.switchLabel}>100 m</Text><Switch value={th100} onValueChange={setTh100} /></View>

        <Text style={styles.sectionTitle}>4. Explicit Privacy &amp; Background Consent</Text>
        <View style={styles.switchRow}>
          <Text style={[styles.switchLabel, { flex: 1 }]}>I consent to foreground/background GPS tracking for stop alerts.</Text>
          <Switch value={consent} onValueChange={setConsent} />
        </View>
        <View style={styles.switchRow}>
          <Text style={[styles.switchLabel, { flex: 1 }]}>Send trusted contact SMS alerts (only if Twilio configured).</Text>
          <Switch value={smsConsent} onValueChange={setSmsConsent} />
        </View>

        <TouchableOpacity style={[styles.btn, { marginTop: 16 }]} onPress={handleStartJourney}>
          <Text style={styles.btnText}>Start Background Stop Alert</Text>
        </TouchableOpacity>
      </View>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#070b19", padding: 16 },
  card: {
    backgroundColor: "#111936",
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: "rgba(125,152,255,0.22)",
    marginBottom: 16,
  },
  title: { fontSize: 20, fontWeight: "800", color: "#eef3ff", marginBottom: 6 },
  sectionTitle: { fontSize: 15, fontWeight: "700", color: "#93c5fd", marginTop: 14, marginBottom: 8 },
  muted: { color: "#9aa9d0", fontSize: 13, marginBottom: 4 },
  rowWrap: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 8 },
  chip: { paddingVertical: 8, paddingHorizontal: 12, borderRadius: 10, backgroundColor: "#1e293b" },
  chipActive: { backgroundColor: "#4f7cff" },
  chipText: { color: "#fff", fontWeight: "600", fontSize: 13 },
  input: { backgroundColor: "#070b19", borderRadius: 10, padding: 11, color: "#fff", borderWidth: 1, borderColor: "rgba(125,152,255,0.25)" },
  switchRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingVertical: 6 },
  switchLabel: { color: "#eef3ff", fontSize: 13 },
  btn: { backgroundColor: "#4f7cff", borderRadius: 12, padding: 14, alignItems: "center", justifyContent: "center" },
  btnText: { color: "#fff", fontWeight: "700", fontSize: 15 },
  activeBox: { marginTop: 12, padding: 12, borderRadius: 12, backgroundColor: "rgba(16,185,129,0.16)", borderWidth: 1, borderColor: "#10b981" },
  activeTitle: { color: "#34d399", fontWeight: "800", fontSize: 15, marginBottom: 4 },
});
