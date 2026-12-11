/* Report download (Formspree consent + auto-download), Health CSV, Age Banner, Nav Observer, Filters & Modal. */
window.SMCDownloads = {
  openArtifact: function (path) {
    if (typeof window !== "undefined") window.open(path, "_blank", "noopener");
  }
};

(function () {
  if (typeof document === "undefined") return;

  // 1. Report Age Banner live updater
  const ageBanner = document.getElementById("report-age");
  const genAttr = document.body ? document.body.dataset.generated : "";
  if (ageBanner && genAttr) {
    const genDate = new Date(genAttr);
    function updateAge() {
      if (Number.isNaN(genDate.getTime())) return;
      const mins = Math.max(0, (Date.now() - genDate.getTime()) / 60000);
      let msg = "";
      let cls = "";
      if (mins < 30) {
        const mRound = Math.round(mins);
        msg = "Fresh snapshot, generated " + mRound + (mRound === 1 ? " minute" : " minutes") + " ago (static build auto-published ~every 15 min via GitHub Actions).";
      } else if (mins < 360) {
        msg = "Static snapshot generated " + (mins / 60).toFixed(1) + " hours ago — click Force Refresh to check for newer telemetry.";
        cls = "aging";
      } else {
        msg = "STALE SNAPSHOT: " + (mins / 60).toFixed(1) + " hours old. Click Force Refresh or Rebuild Site.";
        cls = "stale";
      }
      ageBanner.textContent = msg;
      ageBanner.className = "age-banner " + cls;
    }
    updateAge();
    window.setInterval(updateAge, 60000);
  }

  // 2. Smart Force Refresh / Check for update button
  const refreshBtn = document.getElementById("refresh-now");
  function forceCacheBustReload(versionTag) {
    try {
      const url = new URL(window.location.href);
      url.searchParams.set("v", versionTag || String(Date.now()));
      window.location.replace(url.toString());
    } catch (_) {
      window.location.reload();
    }
  }
  if (refreshBtn) {
    const defaultLabel = refreshBtn.textContent || "Force Refresh";
    refreshBtn.addEventListener("click", async function (event) {
      if (event && event.shiftKey) {
        forceCacheBustReload(String(Date.now()));
        return;
      }
      if (refreshBtn.classList.contains("update-available")) {
        forceCacheBustReload(refreshBtn.dataset.nextVersion || String(Date.now()));
        return;
      }
      const ds = (document.body && document.body.dataset) ? document.body.dataset : {};
      const isStatic = ds.staticMode === "true";
      const curGen = ds.generated || "";
      const curRun = ds.runId || "";
      const endpoint = isStatic
        ? ("./data/dashboard.json?t=" + Date.now())
        : ("/api/v1/snapshots/latest?t=" + Date.now());
      const syncEl = document.getElementById("live-monitor-sync");

      refreshBtn.disabled = true;
      refreshBtn.textContent = "Checking...";
      try {
        const resp = await fetch(endpoint, { cache: "no-store" });
        if (!resp.ok) throw new Error("HTTP " + resp.status);
        const d = await resp.json();
        const hasNewGen = !!(d && d.generated_at && d.generated_at !== curGen);
        const hasNewRun = !!(d && d.run_id && curRun && d.run_id !== curRun);
        if (hasNewGen || hasNewRun) {
          forceCacheBustReload(d.generated_at || d.run_id || String(Date.now()));
          return;
        }
        refreshBtn.disabled = false;
        refreshBtn.textContent = "Up to date";
        if (syncEl) {
          syncEl.textContent = "Latest snapshot active (" + new Date().toISOString().slice(11, 19) + " UTC)";
        }
        window.setTimeout(function () {
          if (!refreshBtn.classList.contains("update-available")) {
            refreshBtn.textContent = defaultLabel;
          }
        }, 3000);
      } catch (_) {
        window.location.reload();
      }
    });
  }

  // 3. Header button jumping to download form
  const headerDl = document.getElementById("download-report-open");
  if (headerDl) {
    headerDl.addEventListener("click", function () {
      if (typeof window.SMCSelectTab === "function") {
        window.SMCSelectTab("diagnostics");
      }
      const sec = document.getElementById("report-download");
      if (sec) sec.scrollIntoView({ behavior: "smooth" });
      const emailIn = document.getElementById("download-email");
      if (emailIn) setTimeout(function () { emailIn.focus(); }, 250);
    });
  }

  // 4. Formspree PDF registration + automatic PDF download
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
        if (statusEl) statusEl.textContent = "Registration endpoint is not configured; PDF download is currently unavailable.";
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
          statusEl.textContent = "Form registration failed (" + (err && err.message ? err.message : "network error") + "). Please verify your email and try again.";
        }
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    });
  }

  // 5. Data Health CSV export
  const csvBtn = document.getElementById("download-health-csv");
  if (csvBtn) {
    csvBtn.addEventListener("click", function () {
      const table = document.getElementById("health-table");
      if (!table) return;
      const rows = [];
      table.querySelectorAll("tr").forEach(function (tr) {
        const cells = Array.from(tr.querySelectorAll("th,td")).map(function (c) {
          return '"' + String(c.textContent || "").trim().replace(/"/g, '""') + '"';
        });
        if (cells.length) rows.push(cells.join(","));
      });
      const blob = new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "space_weather_health.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 0);
    });
  }

  // 6. Recent runs history loader on static Pages deployment
  if (document.body && document.body.dataset && document.body.dataset.staticMode === "true") {
    fetch("./data/history.json")
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (rows) {
        if (!Array.isArray(rows) || !rows.length) return;
        const sec = document.getElementById("recent-runs-section");
        const grid = document.getElementById("recent-runs-grid");
        if (!sec || !grid) return;
        const latest = rows.slice(-3).reverse();
        grid.innerHTML = "";
        latest.forEach(function (item) {
          const card = document.createElement("article");
          card.className = "card";
          const h3 = document.createElement("h3");
          h3.textContent = String(item.timestamp || "Unknown").slice(0, 19) + " UTC";
          const big = document.createElement("div");
          big.className = "card-value";
          big.textContent = item.risk === null || item.risk === undefined ? "N/A" : String(Math.round(Number(item.risk))) + "/100";
          const sub = document.createElement("p");
          sub.className = "muted";
          sub.textContent = "Kp " + (item.kp ?? "N/A") + " | Wind " + (item.wind_speed ?? "N/A") + " km/s | Bz " + (item.bz ?? "N/A") + " nT";
          card.appendChild(h3);
          card.appendChild(big);
          card.appendChild(sub);
          grid.appendChild(card);
        });
        sec.hidden = false;
      })
      .catch(function () {});
  }

  // 7. Copy observation time buttons
  document.querySelectorAll(".copy-time").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const val = btn.dataset.time || "";
      try {
        await navigator.clipboard.writeText(val);
        btn.textContent = "Copied!";
        setTimeout(function () { btn.textContent = "Copy time"; }, 1800);
      } catch (_) {
        btn.textContent = val || "Unavailable";
      }
    });
  });

  // 8. Solar observatory imagery category filters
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

  // 9. Sticky nav IntersectionObserver
  const navLinks = Array.from(document.querySelectorAll('.nav-inner a[href^="#"]'));
  if (typeof IntersectionObserver !== "undefined" && navLinks.length) {
    const targets = navLinks.map(function (a) { return document.querySelector(a.getAttribute("href")); }).filter(Boolean);
    const obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          navLinks.forEach(function (a) { a.classList.toggle("active", a.getAttribute("href") === "#" + entry.target.id); });
        }
      });
    }, { rootMargin: "-25% 0px -65% 0px" });
    targets.forEach(function (el) { obs.observe(el); });
  }

  // 10. Fullscreen zoom lightbox for figures and observatory plates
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
