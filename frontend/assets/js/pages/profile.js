window.CC.initAppShell("profile", "User Profile & Trusted Contacts");

async function loadProfile() {
  if (!window.CC.getToken()) {
    location.href = "/login.html";
    return;
  }
  const user = await window.CC.apiFetch("/api/auth/me");
  window.CC.saveAuth(window.CC.getToken(), user);
  document.getElementById("profName").value = user.full_name;
  document.getElementById("profEmail").value = user.email;
  document.getElementById("profPhone").value = user.phone || "";
  document.getElementById("profLang").value = user.preferred_language || "en";

  await Promise.all([loadTrustedContacts(), loadNotifications()]);
}

async function loadTrustedContacts() {
  const list = await window.CC.apiFetch("/api/auth/trusted-contacts");
  const el = document.getElementById("trustedContactsList");
  el.innerHTML = list.map((c) => `
    <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 0; border-bottom:1px solid var(--border);">
      <div><strong>${window.CC.escapeHtml(c.name)}</strong> (${window.CC.escapeHtml(c.relationship)}) • ${window.CC.escapeHtml(c.phone)}</div>
      <button class="btn btn-sm btn-danger" onclick="removeContact(${c.id})">Delete</button>
    </div>
  `).join("") || `<div class="muted">No trusted contacts added yet.</div>`;
}

window.removeContact = async function (id) {
  await window.CC.apiFetch(`/api/auth/trusted-contacts/${id}`, { method: "DELETE" });
  await loadTrustedContacts();
};

async function loadNotifications() {
  const rows = await window.CC.apiFetch("/api/auth/notifications");
  const el = document.getElementById("profileNotifications");
  el.innerHTML = rows.map((n) => `
    <div style="display:flex; justify-content:space-between; align-items:center; padding:10px 0; border-bottom:1px solid var(--border); gap:12px;">
      <div>
        <strong>${window.CC.escapeHtml(n.title)}</strong> <span class="badge">${window.CC.escapeHtml(n.category)}</span>
        <div class="muted">${window.CC.escapeHtml(n.message)}</div>
      </div>
      ${n.is_read ? `<span class="muted">Read</span>` : `<button class="btn btn-sm" onclick="markRead(${n.id})">Mark Read</button>`}
    </div>
  `).join("") || "No notifications.";
}

window.markRead = async function (id) {
  await window.CC.apiFetch(`/api/auth/notifications/${id}/read`, { method: "POST" });
  await loadNotifications();
};

document.getElementById("profileForm").onsubmit = async (e) => {
  e.preventDefault();
  const updated = await window.CC.apiFetch("/api/auth/profile", {
    method: "PUT",
    body: JSON.stringify({
      full_name: document.getElementById("profName").value.trim(),
      phone: document.getElementById("profPhone").value.trim(),
      preferred_language: document.getElementById("profLang").value,
    }),
  });
  window.CC.saveAuth(window.CC.getToken(), updated);
  window.CC.showToast("Profile Saved", "Your account profile has been updated.");
};

document.getElementById("trustedContactForm").onsubmit = async (e) => {
  e.preventDefault();
  await window.CC.apiFetch("/api/auth/trusted-contacts", {
    method: "POST",
    body: JSON.stringify({
      name: document.getElementById("tcName").value.trim(),
      phone: document.getElementById("tcPhone").value.trim(),
      relationship: document.getElementById("tcRel").value.trim() || "Family",
      notify_on_sos: true,
      share_live_location: true,
    }),
  });
  document.getElementById("trustedContactForm").reset();
  document.getElementById("tcRel").value = "Family";
  await loadTrustedContacts();
};

loadProfile();
