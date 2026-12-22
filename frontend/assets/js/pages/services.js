window.CC.initAppShell("services", "Verified Government Services");

(async () => {
  const lang = localStorage.getItem("cc_lang") || "en";
  const services = await window.CC.apiFetch("/api/city/services");
  document.getElementById("servicesGrid").innerHTML = services.map((s) => `
    <article class="card" style="display:flex; flex-direction:column; gap:10px;">
      <div style="display:flex; justify-content:space-between; gap:8px; align-items:flex-start;">
        <h2 class="card-title">${window.CC.escapeHtml(lang === "kn" && s.title_kn ? s.title_kn : s.title)}</h2>
        <span class="badge badge-success">Verified Link</span>
      </div>
      <span class="badge" style="width:fit-content;">${window.CC.escapeHtml(s.category)}</span>
      <p class="muted" style="margin:0;">${window.CC.escapeHtml(s.summary)}</p>
      <div style="font-size:0.86rem;"><strong>Required Documents:</strong> ${window.CC.escapeHtml(s.required_documents)}</div>
      ${s.helpline ? `<div style="font-size:0.86rem;"><strong>Official Helpline:</strong> <a href="tel:${window.CC.escapeHtml(s.helpline)}" style="color:var(--primary)">${window.CC.escapeHtml(s.helpline)}</a></div>` : ""}
      <div style="margin-top:auto; padding-top:8px;">
        <a href="${window.CC.escapeHtml(s.official_portal_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm" style="width:100%;">
          Open Official Portal ↗
        </a>
      </div>
    </article>
  `).join("");
})();
