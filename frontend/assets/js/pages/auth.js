window.CC.applyDOMPrefs();

function showAuthError(msg) {
  const el = document.getElementById("authError");
  if (!el) return;
  el.textContent = msg;
  el.style.display = "block";
}

function redirectByRole(user) {
  if (!user) return "/dashboard.html";
  if (user.role === "admin") return "/admin-dashboard.html";
  if (user.role === "bus_driver" || user.role === "ambulance_driver") return "/driver-dashboard.html";
  if (user.role === "visually_impaired") return "/blind-assistance.html";
  return "/dashboard.html";
}

const loginForm = document.getElementById("loginForm");
if (loginForm) {
  loginForm.onsubmit = async (e) => {
    e.preventDefault();
    const btn = document.getElementById("loginBtn");
    btn.disabled = true;
    try {
      const data = await window.CC.apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: document.getElementById("loginEmail").value.trim(),
          password: document.getElementById("loginPassword").value,
        }),
      });
      window.CC.saveAuth(data.access_token, data.user);
      location.href = redirectByRole(data.user);
    } catch (err) {
      showAuthError(err.message);
    } finally {
      btn.disabled = false;
    }
  };
}

const regRole = document.getElementById("regRole");
const driverFields = document.getElementById("driverFields");
if (regRole && driverFields) {
  regRole.onchange = () => {
    const isDrv = regRole.value === "bus_driver" || regRole.value === "ambulance_driver";
    driverFields.style.display = isDrv ? "grid" : "none";
  };
}

const registerForm = document.getElementById("registerForm");
if (registerForm) {
  registerForm.onsubmit = async (e) => {
    e.preventDefault();
    const btn = document.getElementById("regBtn");
    btn.disabled = true;
    try {
      const role = document.getElementById("regRole").value;
      const payload = {
        full_name: document.getElementById("regName").value.trim(),
        phone: document.getElementById("regPhone").value.trim() || null,
        email: document.getElementById("regEmail").value.trim(),
        role,
        preferred_language: document.getElementById("regLang").value,
        password: document.getElementById("regPassword").value,
        license_number: document.getElementById("regLicense").value.trim() || null,
        badge_id: document.getElementById("regBadge").value.trim() || null,
      };
      const data = await window.CC.apiFetch("/api/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      window.CC.saveAuth(data.access_token, data.user);
      location.href = redirectByRole(data.user);
    } catch (err) {
      showAuthError(err.message);
    } finally {
      btn.disabled = false;
    }
  };
}
