import * as Notifications from "expo-notifications";
import { Platform } from "react-native";
import { apiRequest } from "./api";

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowAlert: true,
    shouldPlaySound: true,
    shouldSetBadge: true,
    shouldShowBanner: true,
    shouldShowList: true,
  }),
});

export async function setupAndroidNotifications(): Promise<boolean> {
  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync("stop-alerts", {
      name: "Person Stop Alerts",
      importance: Notifications.AndroidImportance.MAX,
      vibrationPattern: [0, 350, 200, 350],
      sound: "default",
      lockscreenVisibility: Notifications.AndroidNotificationVisibility.PUBLIC,
    });
  }

  const current = await Notifications.getPermissionsAsync();
  let finalStatus = current.status;
  if (finalStatus !== "granted") {
    const req = await Notifications.requestPermissionsAsync();
    finalStatus = req.status;
  }
  if (finalStatus !== "granted") return false;

  try {
    const tokenRes = await Notifications.getExpoPushTokenAsync();
    if (tokenRes && tokenRes.data) {
      await apiRequest("/api/stop-alerts/push-token", {
        method: "POST",
        body: JSON.stringify({
          platform: "android",
          push_token: tokenRes.data,
          device_name: `${Platform.OS}-${Platform.Version}`,
        }),
      });
    }
  } catch {
    // Local notifications remain fully operational even without EAS projectId push token
  }
  return true;
}

export async function sendLocalStopNotification(title: string, body: string, data: Record<string, unknown> = {}): Promise<void> {
  await Notifications.scheduleNotificationAsync({
    content: {
      title,
      body,
      sound: "default",
      priority: Notifications.AndroidNotificationPriority.MAX,
      data,
    },
    trigger: null,
  });
}
