import React, { useState } from "react";
import { Alert, StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";
import { apiRequest, getApiUrl, saveSession, setApiUrl } from "../services/api";
import { UserProfile } from "../types";

interface Props {
  onLoginSuccess: (user: UserProfile) => void;
}

export const LoginScreen: React.FC<Props> = ({ onLoginSuccess }) => {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [serverUrl, setServerUrl] = useState("");
  const [loading, setLoading] = useState(false);

  React.useEffect(() => {
    getApiUrl().then(setServerUrl);
  }, []);

  const handleLogin = async () => {
    if (!email.trim() || !password) {
      Alert.alert("Missing Fields", "Please enter both email and password.");
      return;
    }
    setLoading(true);
    try {
      if (serverUrl.trim()) await setApiUrl(serverUrl.trim());
      const res = await apiRequest<{ access_token: string; user: UserProfile }>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), password }),
      });
      await saveSession(res.access_token, res.user);
      onLoginSuccess(res.user);
    } catch (err) {
      Alert.alert("Sign In Failed", err instanceof Error ? err.message : "Could not connect to server");
    } finally {
      setLoading(false);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.brand}>CityConnect AI</Text>
      <Text style={styles.sub}>Smart Person Stop Alert • Android</Text>

      <Text style={styles.label}>Backend Server URL</Text>
      <TextInput
        style={styles.input}
        value={serverUrl}
        onChangeText={setServerUrl}
        placeholder="http://192.168.1.10:8000"
        placeholderTextColor="#64748b"
        autoCapitalize="none"
      />

      <Text style={styles.label}>Email</Text>
      <TextInput
        style={styles.input}
        value={email}
        onChangeText={setEmail}
        placeholder="passenger@cityconnect.local"
        placeholderTextColor="#64748b"
        autoCapitalize="none"
        keyboardType="email-address"
      />

      <Text style={styles.label}>Password</Text>
      <TextInput
        style={styles.input}
        value={password}
        onChangeText={setPassword}
        placeholder="••••••••"
        placeholderTextColor="#64748b"
        secureTextEntry
      />

      <TouchableOpacity
        style={styles.btn}
        onPress={handleLogin}
        disabled={loading}
        accessibilityRole="button"
        accessibilityLabel="Sign in to CityConnect AI"
      >
        <Text style={styles.btnText}>{loading ? "Signing In..." : "Sign In"}</Text>
      </TouchableOpacity>
    </View>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#070b19", padding: 24, justifyContent: "center" },
  brand: { fontSize: 28, fontWeight: "800", color: "#eef3ff", marginBottom: 4 },
  sub: { fontSize: 14, color: "#9aa9d0", marginBottom: 24 },
  label: { color: "#9aa9d0", fontSize: 13, fontWeight: "600", marginBottom: 6 },
  input: {
    backgroundColor: "#111936",
    borderColor: "rgba(125,152,255,0.28)",
    borderWidth: 1,
    borderRadius: 12,
    padding: 13,
    color: "#eef3ff",
    marginBottom: 16,
  },
  btn: {
    backgroundColor: "#4f7cff",
    borderRadius: 12,
    padding: 15,
    alignItems: "center",
    marginTop: 8,
  },
  btnText: { color: "#fff", fontSize: 16, fontWeight: "700" },
});
