import AsyncStorage from "@react-native-async-storage/async-storage";
import * as Location from "expo-location";
import * as TaskManager from "expo-task-manager";
import { StopAlertJourney, TriggeredAlertPayload } from "../types";
import { apiRequest } from "./api";
import { sendLocalStopNotification } from "./notifications";
import { speakAlert, speakBilingualParts } from "./voice";

export const STOP_ALERT_LOCATION_TASK = "CITYCONNECT_STOP_ALERT_BG_LOCATION";
const KEY_ACTIVE_JOURNEY = "@cc_active_journey";
const KEY_LOCAL_TRIGGERED = "@cc_local_triggered";

function haversineMeters(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const R = 6371000;
  const toRad = (d: number) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

async function runOfflineLocalFallback(journey: StopAlertJourney, lat: number, lng: number): Promise<void> {
  const distM = Math.round(haversineMeters(lat, lng, journey.dest_lat, journey.dest_lng));
  const raw = await AsyncStorage.getItem(KEY_LOCAL_TRIGGERED);
  const triggered = new Set<string>(raw ? JSON.parse(raw) : []);
  const langMode = journey.language || "kn+en";

  if (distM <= 60 && !triggered.has("passenger_arrived")) {
    triggered.add("passenger_arrived");
    await AsyncStorage.setItem(KEY_LOCAL_TRIGGERED, JSON.stringify([...triggered]));
    const kn = "ನೀವು ನಿಮ್ಮ ಗಮ್ಯಸ್ಥಾನ ತಲುಪಿದ್ದೀರಿ.";
    const en = "Your destination has arrived.";
    const title = langMode === "kn+en" ? "ಗಮ್ಯಸ್ಥಾನ ತಲುಪಿದ್ದೀರಿ | Destination Arrived" : (langMode === "kn" ? "ಗಮ್ಯಸ್ಥಾನ ತಲುಪಿದ್ದೀರಿ" : "Destination Arrived");
    const body = langMode === "kn+en" ? `${kn}\n${en}` : (langMode === "kn" ? kn : en);
    await sendLocalStopNotification(title, body, { stage: "passenger_arrived" });
    if (langMode === "kn+en") {
      await speakBilingualParts([{ lang: "kn-IN", text: kn }, { lang: "en-IN", text: en }]);
    } else {
      await speakAlert(langMode === "kn" ? kn : en, langMode);
    }
    await stopBackgroundStopTracking();
    return;
  }

  for (const t of journey.thresholds_m) {
    const stage = `passenger_${t}m`;
    if (distM <= t && !triggered.has(stage)) {
      triggered.add(stage);
      await AsyncStorage.setItem(KEY_LOCAL_TRIGGERED, JSON.stringify([...triggered]));
      const kn = t <= 150 ? "ನಿಮ್ಮ ಬಸ್ ನಿಲ್ದಾಣ ಹತ್ತಿರ ಬರುತ್ತಿದೆ. ದಯವಿಟ್ಟು ಇಳಿಯಲು ಸಿದ್ಧರಾಗಿ." : `ನಿಮ್ಮ ಗಮ್ಯಸ್ಥಾನ ${t} ಮೀಟರ್ ದೂರದಲ್ಲಿದೆ. ನಿಮ್ಮ ಬಸ್ ನಿಲ್ದಾಣ ಹತ್ತಿರ ಬರುತ್ತಿದೆ.`;
      const en = t === 500 ? "Your destination is 500 meters away. Please get ready to exit." : "Your bus stop is approaching. Please get ready to exit.";
      const title = langMode === "kn+en" ? `${journey.destination_name} (${t}m)` : (langMode === "kn" ? `${journey.destination_name} — ${t} ಮೀಟರ್` : `Approaching ${journey.destination_name} (${t}m)`);
      const body = langMode === "kn+en" ? `${kn}\n${en}` : (langMode === "kn" ? kn : en);
      await sendLocalStopNotification(title, body, { stage });
      if (langMode === "kn+en") {
        await speakBilingualParts([{ lang: "kn-IN", text: kn }, { lang: "en-IN", text: en }]);
      } else {
        await speakAlert(langMode === "kn" ? kn : en, langMode);
      }
      break;
    }
  }
}

// Top-level TaskManager definition for Android background & foreground-service location updates
TaskManager.defineTask(STOP_ALERT_LOCATION_TASK, async ({ data, error }) => {
  const rawJourney = await AsyncStorage.getItem(KEY_ACTIVE_JOURNEY);
  if (!rawJourney) return;
  const journey: StopAlertJourney = JSON.parse(rawJourney);
  if (journey.status !== "active") return;

  if (error) {
    const title = journey.language === "kn" ? "GPS ಸಿಗ್ನಲ್ ಕಡಿತಗೊಂಡಿದೆ" : "GPS Tracking Interrupted";
    const body = journey.language === "kn" ? "GPS ಸಿಗ್ನಲ್ ಲಭ್ಯವಿಲ್ಲ." : "GPS tracking is interrupted. Please check location signal.";
    await sendLocalStopNotification(title, body, { stage: "signal_lost" });
    await speakAlert(body, journey.language);
    try {
      await apiRequest(`/api/stop-alerts/journeys/${journey.id}/signal-lost`, { method: "POST" });
    } catch {
      // ignore offline
    }
    return;
  }

  const locations = (data as { locations?: Location.LocationObject[] } | undefined)?.locations;
  if (!locations || !locations.length) return;
  const latest = locations[locations.length - 1];
  const { latitude, longitude, accuracy, speed } = latest.coords;

  try {
    const res = await apiRequest<{ journey: StopAlertJourney; triggered_alerts: TriggeredAlertPayload[] }>(
      `/api/stop-alerts/journeys/${journey.id}/location`,
      {
        method: "POST",
        body: JSON.stringify({
          latitude,
          longitude,
          accuracy_m: accuracy ?? null,
          speed_mps: speed && speed >= 0 ? speed : null,
        }),
      }
    );
    await AsyncStorage.setItem(KEY_ACTIVE_JOURNEY, JSON.stringify(res.journey));
    const trig = new Set<string>(res.journey.triggered_stages || []);
    await AsyncStorage.setItem(KEY_LOCAL_TRIGGERED, JSON.stringify([...trig]));

    for (const al of res.triggered_alerts || []) {
      await sendLocalStopNotification(al.title, al.message, { stage: al.stage, actor: al.actor });
      if (!al.voice_muted) {
        if (al.spoken_parts && al.spoken_parts.length) {
          await speakBilingualParts(al.spoken_parts);
        } else {
          await speakAlert(al.spoken_text, al.language);
        }
      }
    }

    if (res.journey.status === "arrived") {
      await stopBackgroundStopTracking();
    }
  } catch {
    // Internet disconnected — keep local GPS stop alerts working reliably!
    await runOfflineLocalFallback(journey, latitude, longitude);
  }
});

export async function requestLocationPermissionsWithDisclosure(): Promise<{ foreground: boolean; background: boolean }> {
  const fg = await Location.requestForegroundPermissionsAsync();
  if (fg.status !== "granted") {
    return { foreground: false, background: false };
  }
  const bg = await Location.requestBackgroundPermissionsAsync();
  return { foreground: true, background: bg.status === "granted" };
}

export async function startBackgroundStopTracking(journey: StopAlertJourney): Promise<{ backgroundActive: boolean }> {
  await AsyncStorage.setItem(KEY_ACTIVE_JOURNEY, JSON.stringify(journey));
  await AsyncStorage.setItem(KEY_LOCAL_TRIGGERED, JSON.stringify(journey.triggered_stages || []));

  const perms = await requestLocationPermissionsWithDisclosure();
  if (!perms.foreground) {
    throw new Error("Foreground location permission is required to track distance to your stop.");
  }

  const already = await Location.hasStartedLocationUpdatesAsync(STOP_ALERT_LOCATION_TASK);
  if (already) {
    await Location.stopLocationUpdatesAsync(STOP_ALERT_LOCATION_TASK);
  }

  await Location.startLocationUpdatesAsync(STOP_ALERT_LOCATION_TASK, {
    accuracy: Location.Accuracy.High,
    timeInterval: 5000,
    distanceInterval: 15,
    showsBackgroundLocationIndicator: true,
    foregroundService: {
      notificationTitle: "CityConnect AI Stop Alert Active",
      notificationBody: `Tracking GPS distance to ${journey.destination_name}. Tap to manage.`,
      notificationColor: "#4f7cff",
    },
  });

  return { backgroundActive: perms.background };
}

export async function stopBackgroundStopTracking(): Promise<void> {
  try {
    const started = await Location.hasStartedLocationUpdatesAsync(STOP_ALERT_LOCATION_TASK);
    if (started) {
      await Location.stopLocationUpdatesAsync(STOP_ALERT_LOCATION_TASK);
    }
  } catch {
    // ignore if task not running
  }
  await AsyncStorage.multiRemove([KEY_ACTIVE_JOURNEY, KEY_LOCAL_TRIGGERED]);
}
