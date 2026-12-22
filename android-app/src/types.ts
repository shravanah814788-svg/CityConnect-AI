export type LanguageCode = "en" | "kn" | "kn+en";
export type StopAlertMode = "destination" | "bus_passenger" | "blind_mode";

export interface UserProfile {
  id: number;
  full_name: string;
  email: string;
  role: string;
  preferred_language: LanguageCode;
}

export interface BusStopItem {
  id: number;
  name: string;
  name_kn?: string | null;
  latitude: number;
  longitude: number;
  stop_order: number;
  landmark?: string | null;
}

export interface BusRouteItem {
  id: number;
  route_code: string;
  name: string;
  name_kn?: string | null;
  origin: string;
  destination: string;
  stops: BusStopItem[];
}

export interface BusLiveItem {
  id: number;
  bus_number: string;
  operating_status: string;
  availability: string;
  has_live_gps: boolean;
  latitude: number | null;
  longitude: number | null;
  speed_kmh: number | null;
  route?: { id: number; route_code: string; name: string } | null;
}

export interface StopAlertJourney {
  id: number;
  mode: StopAlertMode;
  destination_name: string;
  destination_name_kn?: string | null;
  dest_lat: number;
  dest_lng: number;
  bus_id?: number | null;
  route_id?: number | null;
  stop_id?: number | null;
  thresholds_m: number[];
  triggered_stages: string[];
  trusted_contact_sms_consent: boolean;
  language: LanguageCode;
  voice_muted: boolean;
  status: "active" | "arrived" | "stopped" | "signal_lost";
  last_user_lat?: number | null;
  last_user_lng?: number | null;
  last_distance_m?: number | null;
  last_bus_distance_m?: number | null;
  last_eta_min?: number | null;
  bus_tracking?: {
    bus_id: number;
    bus_number: string;
    has_live_gps: boolean;
    latitude: number | null;
    longitude: number | null;
  } | null;
}

export interface TriggeredAlertPayload {
  stage: string;
  actor: string;
  distance_m: number;
  title: string;
  message: string;
  spoken_text: string;
  spoken_parts?: Array<{ lang: string; text: string }>;
  language: LanguageCode;
  voice_muted: boolean;
}
