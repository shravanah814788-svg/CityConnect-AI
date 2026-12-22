window.CC.initAppShell("admin-dashboard", "Administrator Control Center");

const user = window.CC.getUser();
let cachedAmbulances = [];

function showAdminError(msg) {
  const el = document.getElementById("adminAccessWarning");
  el.textContent = msg;
  el.style.display = "block";
  document.getElementById("adminMainWrap").style.display = "none";
}

async function loadAdminAll() {
  if (!window.CC.getToken() || !user || user.role !== "admin") {
    showAdminError("Administrator privileges required. Please sign in with an Admin account.");
    return;
  }

  try {
    const [stats, emergencies, drivers, buses, ambs, reports, users, logs] = await Promise.all([
      window.CC.apiFetch("/api/admin/stats"),
      window.CC.apiFetch("/api/admin/emergencies"),
      window.CC.apiFetch("/api/admin/drivers"),
      window.CC.apiFetch("/api/admin/buses"),
      window.CC.apiFetch("/api/admin/ambulances"),
      window.CC.apiFetch("/api/admin/reports"),
      window.CC.apiFetch("/api/admin/users"),
      window.CC.apiFetch("/api/admin/audit-logs"),
    ]);

    cachedAmbulances = ambs;

    document.getElementById("adminStatsGrid").innerHTML = [
      ["Users / Drivers", `${stats.users_total} / ${stats.drivers_total}`, `${stats.drivers_verified} verified drivers`],
      ["Live GPS Buses", `${stats.buses_tracking_live} / ${stats.buses_total}`, `${stats.bus_routes_total} active routes`],
      ["Active Emergencies", `${stats.emergencies_active}`, `${stats.emergencies_pending} pending dispatch`],
      ["AI Chats / Reports", `${stats.chat_messages_total} / ${stats.civic_reports_total}`, `${stats.active_tracking_sessions} active GPS sessions`],
    ].map(([label, val, sub]) => `
      <div class="stat-card">
        <span class="muted">${label}</span>
        <span class="stat-value">${val}</span>
        <span class="muted">${sub}</span>
      </div>
    `).join("");

    // Emergencies
    const ambOptions = ambs
      .filter((a) => a.is_verified && a.driver_id)
      .map((a) => `<option value="${a.id}">${window.CC.escapeHtml(a.vehicle_number)} (${window.CC.escapeHtml(a.driver_name || "Driver")})</option>`)
      .join("");

    document.getElementById("adminEmergenciesList").innerHTML = emergencies.map((e) => `
      <div class="stat-card" style="padding:12px;">
        <div style="display:flex; justify-content:space-between; gap:8px;">
          <strong>#${e.id} ${window.CC.escapeHtml(e.emergency_type)}</strong>
          <span class="badge ${e.confirmed_by_driver ? "badge-success" : "badge-warning"}">${window.CC.escapeHtml(e.status)}</span>
        </div>
        <div class="muted" style="font-size:0.84rem;">${window.CC.escapeHtml(e.dispatch_confirmation_label)}</div>
        ${e.status === "pending" && ambOptions ? `
          <div style="display:flex; gap:8px; margin-top:8px;">
            <select id="assignAmb-${e.id}" class="input" style="padding:6px;">${ambOptions}</select>
            <button class="btn btn-sm btn-primary" onclick="assignAmb(${e.id})">Assign</button>
          </div>` : ""}
      </div>
    `).join("") || `<div class="muted">No emergency requests yet.</div>`;

    // Drivers
    document.getElementById("adminDriversList").innerHTML = drivers.map((d) => `
      <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 0; border-bottom:1px solid var(--border); gap:8px;">
        <div>
          <strong>#${d.id} ${window.CC.escapeHtml(d.full_name || "")}</strong> (${window.CC.escapeHtml(d.driver_type)})<br>
          <span class="muted" style="font-size:0.82rem;">License: ${window.CC.escapeHtml(d.license_number)} • On duty: ${d.is_on_duty ? "Yes" : "No"}</span>
        </div>
        <button class="btn btn-sm ${d.is_verified ? "btn-success" : "btn-warning"}" onclick="toggleDriverVerify(${d.id}, ${!d.is_verified})">
          ${d.is_verified ? "Verified ✓" : "Verify Driver"}
        </button>
      </div>
    `).join("") || `<div class="muted">No drivers registered.</div>`;

    // Buses table
    document.getElementById("adminBusesTable").innerHTML = `
      <table><thead><tr><th>Bus</th><th>Route</th><th>Status</th><th>GPS</th><th></th></tr></thead><tbody>
      ${buses.map((b) => `
        <tr>
          <td><strong>${window.CC.escapeHtml(b.bus_number)}</strong></td>
          <td>${window.CC.escapeHtml(b.route_code || "-")}</td>
          <td>${window.CC.escapeHtml(b.operating_status)}</td>
          <td>${b.is_tracking_active ? "🟢 Live" : "Offline"}</td>
          <td><button class="btn btn-sm btn-danger" onclick="deleteBus(${b.id})">Delete</button></td>
        </tr>
      `).join("")}
      </tbody></table>
    `;

    // Ambulances table
    document.getElementById("adminAmbsTable").innerHTML = `
      <table><thead><tr><th>Unit</th><th>Provider</th><th>Driver</th><th>Status</th><th></th></tr></thead><tbody>
      ${ambs.map((a) => `
        <tr>
          <td><strong>${window.CC.escapeHtml(a.vehicle_number)}</strong></td>
          <td>${window.CC.escapeHtml(a.provider_name)}</td>
          <td>${window.CC.escapeHtml(a.driver_name || "-")}</td>
          <td>${window.CC.escapeHtml(a.availability_status)}</td>
          <td><button class="btn btn-sm btn-danger" onclick="deleteAmb(${a.id})">Delete</button></td>
        </tr>
      `).join("")}
      </tbody></table>
    `;

    // Reports
    document.getElementById("adminReportsList").innerHTML = reports.map((r) => `
      <div style="padding:10px 0; border-bottom:1px solid var(--border); display:flex; justify-content:space-between; align-items:center; gap:10px;">
        <div>
          <strong>#${r.id} ${window.CC.escapeHtml(r.category)}</strong> — <span class="badge">${window.CC.escapeHtml(r.status)}</span>
          <div class="muted">${window.CC.escapeHtml(r.location_text)}</div>
        </div>
        <select class="input" style="width:auto; padding:6px;" onchange="updateReportStatus(${r.id}, this.value)">
          <option value="Submitted" ${r.status === "Submitted" ? "selected" : ""}>Submitted</option>
          <option value="In Progress" ${r.status === "In Progress" ? "selected" : ""}>In Progress</option>
          <option value="Resolved" ${r.status === "Resolved" ? "selected" : ""}>Resolved</option>
        </select>
      </div>
    `).join("") || `<div class="muted">No civic reports submitted.</div>`;

    // Users & Logs
    document.getElementById("adminUsersList").innerHTML = users.map((u) => `
      <div style="display:flex; justify-content:space-between; padding:6px 0; border-bottom:1px solid var(--border); font-size:0.86rem;">
        <span><strong>${window.CC.escapeHtml(u.full_name)}</strong> (${window.CC.escapeHtml(u.role)})</span>
        <span class="badge">${u.is_active ? "Active" : "Disabled"}</span>
      </div>
    `).join("");

    document.getElementById("adminAuditList").innerHTML = logs.slice(0, 15).map((l) => `
      <div>• [${window.CC.escapeHtml(l.action)}] ${window.CC.escapeHtml(l.resource_type)}#${window.CC.escapeHtml(l.resource_id || "")}</div>
    `).join("");
  } catch (err) {
    showAdminError(err.message);
  }
}

window.assignAmb = async function (reqId) {
  const sel = document.getElementById(`assignAmb-${reqId}`);
  if (!sel) return;
  await window.CC.apiFetch(`/api/admin/emergencies/${reqId}/assign`, {
    method: "POST",
    body: JSON.stringify({ ambulance_id: parseInt(sel.value, 10) }),
  });
  window.CC.showToast("Assigned", `Ambulance assigned to #${reqId}. Awaiting driver confirmation.`);
  await loadAdminAll();
};

window.toggleDriverVerify = async function (driverId, val) {
  await window.CC.apiFetch(`/api/admin/drivers/${driverId}/verify`, {
    method: "PATCH",
    body: JSON.stringify({ is_verified: val }),
  });
  await loadAdminAll();
};

window.deleteBus = async function (id) {
  await window.CC.apiFetch(`/api/admin/buses/${id}`, { method: "DELETE" });
  await loadAdminAll();
};

window.deleteAmb = async function (id) {
  await window.CC.apiFetch(`/api/admin/ambulances/${id}`, { method: "DELETE" });
  await loadAdminAll();
};

window.updateReportStatus = async function (id, status) {
  await window.CC.apiFetch(`/api/admin/reports/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });
  window.CC.showToast("Report Updated", `Report #${id} set to ${status}.`);
};

document.getElementById("adminAddBusForm").onsubmit = async (e) => {
  e.preventDefault();
  const routeId = document.getElementById("admBusRouteId").value;
  const drvId = document.getElementById("admBusDriverId").value;
  await window.CC.apiFetch("/api/admin/buses", {
    method: "POST",
    body: JSON.stringify({
      bus_number: document.getElementById("admBusNum").value.trim(),
      registration_number: document.getElementById("admBusReg").value.trim(),
      route_id: routeId ? parseInt(routeId, 10) : null,
      driver_id: drvId ? parseInt(drvId, 10) : null,
    }),
  });
  e.target.reset();
  await loadAdminAll();
};

document.getElementById("adminAddAmbForm").onsubmit = async (e) => {
  e.preventDefault();
  const drvId = document.getElementById("admAmbDriverId").value;
  await window.CC.apiFetch("/api/admin/ambulances", {
    method: "POST",
    body: JSON.stringify({
      vehicle_number: document.getElementById("admAmbNum").value.trim(),
      provider_name: document.getElementById("admAmbProv").value.trim(),
      vehicle_type: document.getElementById("admAmbType").value,
      driver_id: drvId ? parseInt(drvId, 10) : null,
      is_verified: true,
    }),
  });
  e.target.reset();
  await loadAdminAll();
};

document.getElementById("adminRefreshBtn").onclick = loadAdminAll;
loadAdminAll();
