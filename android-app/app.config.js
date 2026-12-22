export default {
  expo: {
    name: "CityConnect AI",
    slug: "cityconnect-ai",
    version: "1.0.0",
    orientation: "portrait",
    userInterfaceStyle: "dark",
    android: {
      package: "com.cityconnect.ai",
      permissions: [
        "ACCESS_COARSE_LOCATION",
        "ACCESS_FINE_LOCATION",
        "ACCESS_BACKGROUND_LOCATION",
        "FOREGROUND_SERVICE",
        "FOREGROUND_SERVICE_LOCATION",
        "POST_NOTIFICATIONS",
        "VIBRATE"
      ],
      config: {
        googleMaps: {
          apiKey: process.env.EXPO_PUBLIC_GOOGLE_MAPS_ANDROID_KEY || ""
        }
      }
    },
    plugins: [
      [
        "expo-location",
        {
          locationAlwaysAndWhenInUsePermission:
            "CityConnect AI needs background location access to alert you before reaching your selected bus stop even when the app is minimized.",
          isAndroidBackgroundLocationEnabled: true,
          isAndroidForegroundServiceEnabled: true
        }
      ],
      [
        "expo-notifications",
        {
          color: "#4f7cff"
        }
      ]
    ]
  }
};
