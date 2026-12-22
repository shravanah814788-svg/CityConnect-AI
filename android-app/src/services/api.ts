import AsyncStorage from "@react-native-async-storage/async-storage";

const DEFAULT_API_URL = process.env.EXPO_PUBLIC_API_URL || "http://10.0.2.2:8000";
const KEY_API_URL = "@cc_api_url";
const KEY_TOKEN = "@cc_auth_token";
const KEY_USER = "@cc_user_profile";

export async function getApiUrl(): Promise<string> {
  return (await AsyncStorage.getItem(KEY_API_URL)) || DEFAULT_API_URL;
}

export async function setApiUrl(url: string): Promise<void> {
  await AsyncStorage.setItem(KEY_API_URL, url.replace(/\/+$/, ""));
}

export async function getToken(): Promise<string | null> {
  return AsyncStorage.getItem(KEY_TOKEN);
}

export async function saveSession(token: string, user: unknown): Promise<void> {
  await AsyncStorage.setItem(KEY_TOKEN, token);
  await AsyncStorage.setItem(KEY_USER, JSON.stringify(user));
}

export async function clearSession(): Promise<void> {
  await AsyncStorage.multiRemove([KEY_TOKEN, KEY_USER, "@cc_active_journey", "@cc_local_triggered"]);
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const baseUrl = await getApiUrl();
  const token = await getToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const resp = await fetch(`${baseUrl}${path}`, { ...options, headers });
  const text = await resp.text();
  let json: Record<string, unknown> | null = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = { detail: text };
  }
  if (!resp.ok) {
    const detail = (json && (json.detail || json.message)) || `HTTP ${resp.status}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return json as T;
}

export async function openLiveWebSocket(onEvent: (data: Record<string, unknown>) => void): Promise<WebSocket | null> {
  const token = await getToken();
  if (!token) return null;
  const baseUrl = await getApiUrl();
  const wsUrl = baseUrl.replace(/^http/, "ws") + `/ws/live?token=${encodeURIComponent(token)}`;
  const ws = new WebSocket(wsUrl);
  ws.onmessage = (evt) => {
    try {
      const parsed = JSON.parse(String(evt.data));
      onEvent(parsed);
    } catch {
      // ignore invalid frames
    }
  };
  return ws;
}
