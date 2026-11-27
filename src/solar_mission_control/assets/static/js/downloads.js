/* Report download form (Formspree consent + auto-download), imagery filters, and plate zoom modal. */
window.SMCDownloads = {
  openArtifact: function (path) {
    if (typeof window !== "undefined") window.open(path, "_blank", "noopener");
  }
};

(function () {
  if (typeof document === "undefined") return;

  // 1. Formspree PDF registration + automatic PDF download
  const form = document.getElementById("download-form");
  const statusEl = document.getElementById("download-status");
  const submitBtn = document.getElementById("download-submit");
  if (form) {
    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      if (typeof form.reportValidity === "function" && !form.reportValidity()) return;

      const endpoint = form.dataset.downloadEndpoint || form.getAttribute("action") || "";
      const reportFile = form.dataset.reportFile || "solar_mission_control_report.pdf";
      if (!endpoint) {
        if (statusEl) statusEl.textContent = "Registration endpoint is not configured; use Direct PDF Download below.";
        return;
      }

      if (submitBtn) submitBtn.disabled = true;
      if (statusEl) statusEl.textContent = "Recording your consent and preparing download...";
      try {
        const data = new FormData(form);
        data.set("report", reportFile);
        data.set("page", window.location.origin + window.location.pathname);
        data.set("submitted_at", new Date().toISOString());

        const resp = await fetch(endpoint, {
          method: "POST",
          body: data,
          headers: { Accept: "application/json" }
        });
        if (!resp.ok) {
          let detail = "registration failed (" + resp.status + ")";
          try {
            const payload = await resp.json();
            if (payload && Array.isArray(payload.errors) && payload.errors.length) {
              detail = payload.errors.map(function (e) { return e.message || e.code || "error"; }).join("; ");
            }
          } catch (_) {}
          throw new Error(detail);
        }

        if (statusEl) statusEl.textContent = "Thank you! Starting your PDF download now.";
        const link = document.createElement("a");
        link.href = reportFile;
        link.download = reportFile.split("/").pop() || "solar_mission_control_report.pdf";
        document.body.appendChild(link);
        link.click();
        link.remove();
        form.reset();
      } catch (err) {
        if (statusEl) {
          statusEl.textContent = "Form registration failed (" + (err && err.message ? err.message : "network error") + "). You can use Direct PDF Download below.";
        }
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    });
  }

  // 2. Solar observatory imagery category filters
  const filterBtns = document.querySelectorAll(".filter-btn[data-filter]");
  const imageryCards = document.querySelectorAll(".imagery-grid .plate-card");
  filterBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      const cat = btn.dataset.filter || "all";
      filterBtns.forEach(function (b) { b.classList.toggle("active", b === btn); });
      imageryCards.forEach(function (card) {
        card.hidden = cat !== "all" && card.dataset.category !== cat;
      });
    });
  });

  // 3. Fullscreen zoom lightbox for figures and observatory plates
  const modal = document.getElementById("image-modal");
  const modalImg = document.getElementById("modal-image");
  const modalTitle = document.getElementById("modal-title");
  const modalMeta = document.getElementById("modal-meta");
  const modalClose = document.getElementById("modal-close");
  function closeModal() {
    if (!modal) return;
    modal.classList.remove("open");
    modal.setAttribute("aria-hidden", "true");
    if (modalImg) modalImg.src = "";
  }
  document.querySelectorAll(".open-image").forEach(function (btn) {
    btn.addEventListener("click", function () {
      if (!modal || !modalImg) return;
      modalImg.src = btn.dataset.src || "";
      if (modalTitle) modalTitle.textContent = btn.dataset.title || "";
      if (modalMeta) modalMeta.textContent = btn.dataset.meta || "";
      modal.classList.add("open");
      modal.setAttribute("aria-hidden", "false");
      if (modalClose) modalClose.focus();
    });
  });
  if (modalClose) modalClose.addEventListener("click", closeModal);
  if (modal) modal.addEventListener("click", function (e) { if (e.target === modal) closeModal(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeModal(); });
})();
