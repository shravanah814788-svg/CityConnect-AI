import React, { useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import MapView, { Circle, Marker } from "react-native-maps";
import * as Location from "expo-location";
import { apiRequest } from "../services/api";
import { BusLiveItem, StopAlertJourney } from "../types";

interface Props {
  activeJourney: StopAlertJourney | null;
}

export const MapTrackingScreen: React.FC<Props> = ({ activeJourney }) => {
  const [userPos, setUserPos] = useState<{ lat: number; lng: number } | null>(null);
  const [liveBuses, setLiveBuses] = useState<BusLiveItem[]>([]);

  useEffect(() => {
    let mounted = true;
    Location.getForegroundPermissionsAsync().then(async (perm) => {
      if (perm.status === "granted") {
        const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
        if (mounted) setUserPos({ lat: pos.coords.latitude, lng: pos.coords.longitude });
      }
    }).catch(() => {});

    apiRequest<BusLiveItem[]>("/api/buses/live?only_active_gps=true")
      .then((rows) => { if (mounted) setLiveBuses(rows); })
      .catch(() => {});

    return () => { mounted = false; };
  }, [activeJourney]);

  const initialRegion = {
    latitude: activeJourney?.dest_lat || userPos?.lat || 12.9716,
    longitude: activeJourney?.dest_lng || userPos?.lng || 77.5946,
    latitudeDelta: 0.04,
    longitudeDelta: 0.04,
  };

  return (
    <View style={styles.container}>
      <MapView style={styles.map} initialRegion={initialRegion} showsUserLocation={Boolean(userPos)}>
        {activeJourney ? (
          <>
            <Marker
              coordinate={{ latitude: activeJourney.dest_lat, longitude: activeJourney.dest_lng }}
              title={activeJourney.destination_name}
              pinColor="#ef4444"
            />
            {activeJourney.thresholds_m.map((radius) => (
              <Circle
                key={radius}
                center={{ latitude: activeJourney.dest_lat, longitude: activeJourney.dest_lng }}
                radius={radius}
                strokeColor="rgba(79,124,255,0.7)"
                fillColor="rgba(79,124,255,0.08)"
              />
            ))}
          </>
        ) : null}

        {liveBuses.map((b) =>
          b.has_live_gps && b.latitude != null && b.longitude != null ? (
            <Marker
              key={b.id}
              coordinate={{ latitude: b.latitude, longitude: b.longitude }}
              title={`Bus ${b.bus_number}`}
              description={b.route ? `${b.route.route_code} • ${b.operating_status}` : b.operating_status}
              pinColor="#38bdf8"
            />
          ) : null
        )}
      </MapView>

      <View style={styles.footerCard}>
        {activeJourney ? (
          <>
            <Text style={styles.title}>{activeJourney.destination_name}</Text>
            <Text style={styles.muted}>
              Passenger distance: {activeJourney.last_distance_m != null ? `${Math.round(activeJourney.last_distance_m)} m` : "Waiting GPS"}
              {"  •  "}
              ETA: {activeJourney.last_eta_min != null ? `~${activeJourney.last_eta_min} min` : "--"}
            </Text>
            {activeJourney.mode === "bus_passenger" ? (
              <Text style={styles.muted}>
                Bus distance: {activeJourney.last_bus_distance_m != null ? `${Math.round(activeJourney.last_bus_distance_m)} m` : "Waiting driver GPS"}
              </Text>
            ) : null}
          </>
        ) : (
          <Text style={styles.muted}>
            Live buses actively transmitting GPS: {liveBuses.length}. Start a Stop Alert journey to view threshold rings.
          </Text>
        )}
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#070b19" },
  map: { flex: 1 },
  footerCard: {
    backgroundColor: "#111936",
    padding: 16,
    borderTopWidth: 1,
    borderColor: "rgba(125,152,255,0.25)",
  },
  title: { color: "#eef3ff", fontSize: 16, fontWeight: "700", marginBottom: 4 },
  muted: { color: "#9aa9d0", fontSize: 13 },
});
