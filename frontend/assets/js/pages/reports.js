window.CC.initAppShell("reports", "Civic Problem Reports");

let repCoords = window.CCMap.getCachedGPS();

async function loadMyReports() {
  if (!window.CC.getToken()) return;
  try {
    const list = await window.CC.apiFetch("/api/city/reports/my");
    const box = document.getElementById("myReportsList");
    if (!list.length) {
      box.textContent = "You have not submitted any civic reports yet.";
      return;
    }
    box.innerHTML = list.map((r) => `
      <div class="stat-card" style="padding:12px; margin-bottom:10px;">
        <div style="display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap;">
          <strong>#${r.id} • ${window.CC.escapeHtml(r.category)}</strong>
          <span class="badge ${r.status === "Resolved" ? "badge-success" : r.status === "In Progress" ? "badge-warning" : ""}">${window.CC.escapeHtml(r.status)}</span>
        </div>
        <div class="muted">${window.CC.escapeHtml(r.location_text)}</div>
        <p style="margin:6px 0 0; font-size:0.9rem;">${window.CC.escapeHtml(r.description)}</p>
        ${r.photo_path ? `<img src="${window.CC.escapeHtml(r.photo_path)}" alt="Uploaded report photo" style="margin-top:8px; max-height:140px; border-radius:10px; object-fit:cover;">` : ""}
        ${r.admin_note ? `<div class="muted" style="margin-top:6px;">Admin note: ${window.CC.escapeHtml(r.admin_note)}</div>` : ""}
      </div>
    `).join("");
  } catch {}
}

document.getElementById("repGpsBtn").onclick = async () => {
  try {
    repCoords = await window.CCMap.requestUserGPS();
    document.getElementById("repLocation").value = `GPS (${repCoords.lat.toFixed(5)}, ${repCoords.lng.toFixed(5)})`;
  } catch (err) {
    window.CC.showToast("GPS Error", err.message);
  }
};

document.getElementById("civicReportForm").onsubmit = async (e) => {
  e.preventDefault();
  if (!window.CC.getToken()) {
    location.href = "/login.html";
    return;
  }
  const btn = document.getElementById("submitReportBtn");
  btn.disabled = true;
  try {
    const fd = new FormData();
    fd.append("category", document.getElementById("repCategory").value);
    fd.append("location_text", document.getElementById("repLocation").value.trim());
    fd.append("description", document.getElementById("repDesc").value.trim());
    if (repCoords) {
      fd.append("latitude", String(repCoords.lat));
      fd.append("longitude", String(repCoords.lng));
    }
    const file = document.getElementById("repPhoto").files[0];
    if (file) fd.append("photo", file);

    await window.CC.apiFetch("/api/city/reports", { method: "POST", body: fd });
    window.CC.showToast("Report Submitted", "Saved for CityConnect administrator tracking.");
    document.getElementById("civicReportForm").reset();
    await loadMyReports();
  } catch (err) {
    window.CC.showToast("Submit Failed", err.message);
  } finally {
    btn.disabled = false;
  }
};

loadMyReports();
