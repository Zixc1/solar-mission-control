/* Live Risk Monitor (UTC clock, SSE/60s polling updates), Widescreen/Fullscreen Monitor toggles & Feed filters. */
(function () {
  "use strict";
  if (typeof document === "undefined" || typeof window === "undefined") return;

  // 1. Widescreen Monitor Mode Toggle (persisted in localStorage)
  const wideBtn = document.getElementById("widescreen-toggle");
  function applyWideMode(on) {
    document.body.classList.toggle("widescreen-mode", !!on);
    if (wideBtn) {
      wideBtn.setAttribute("aria-pressed", on ? "true" : "false");
      const lbl = wideBtn.querySelector(".btn-label");
      if (lbl) lbl.textContent = on ? "Standard Width" : "Wide Screen";
      else wideBtn.textContent = on ? "Standard Width" : "Wide Screen";
    }
    window.dispatchEvent(new CustomEvent("smc-layout-changed", { detail: { widescreen: !!on } }));
  }

  let savedWide = false;
  try {
    savedWide = window.localStorage.getItem("smc-widescreen") === "1";
  } catch (_) {}
  applyWideMode(savedWide);

  if (wideBtn) {
    wideBtn.addEventListener("click", function () {
      const next = !document.body.classList.contains("widescreen-mode");
      try {
        window.localStorage.setItem("smc-widescreen", next ? "1" : "0");
      } catch (_) {}
      applyWideMode(next);
    });
  }

  // Keyboard shortcut 'W' for widescreen monitor toggle outside inputs
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "w" && ev.key !== "W") return;
    if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const tag = (ev.target && ev.target.tagName) ? ev.target.tagName.toLowerCase() : "";
    if (tag === "input" || tag === "textarea" || tag === "select" || (ev.target && ev.target.isContentEditable)) return;
    if (wideBtn) wideBtn.click();
  });

  // 2. Fullscreen Monitor Toggle
  const fsBtn = document.getElementById("fullscreen-toggle");
  if (fsBtn) {
    if (!document.fullscreenEnabled && !document.documentElement.requestFullscreen) {
      fsBtn.hidden = true;
    } else {
      function syncFsLabel() {
        const active = !!document.fullscreenElement;
        fsBtn.setAttribute("aria-pressed", active ? "true" : "false");
        fsBtn.textContent = active ? "Exit Fullscreen" : "Fullscreen";
        window.dispatchEvent(new CustomEvent("smc-layout-changed", { detail: { fullscreen: active } }));
      }
      fsBtn.addEventListener("click", function () {
        if (document.fullscreenElement) {
          document.exitFullscreen().catch(function () {});
        } else if (document.documentElement.requestFullscreen) {
          document.documentElement.requestFullscreen().catch(function () {});
        }
      });
      document.addEventListener("fullscreenchange", syncFsLabel);
    }
  }

  // 3. Live UTC Clock & Freshness Ticker in Live Risk Monitor
  const clockEl = document.getElementById("live-utc-clock");
  const ageEl = document.getElementById("live-monitor-age");
  let currentGeneratedIso = document.body ? (document.body.dataset.generated || "") : "";

  function tickClock() {
    if (clockEl) {
      const iso = new Date().toISOString();
      clockEl.textContent = iso.slice(0, 10) + " " + iso.slice(11, 19) + " UTC";
    }
    if (ageEl && currentGeneratedIso) {
      const ms = Date.parse(currentGeneratedIso);
      if (Number.isFinite(ms)) {
        const sec = Math.max(0, Math.floor((Date.now() - ms) / 1000));
        const mins = Math.floor(sec / 60);
        const rem = sec % 60;
        ageEl.textContent = mins >= 60
          ? "Age: " + (mins / 60).toFixed(1) + "h"
          : "Updated " + mins + "m " + rem + "s ago";
      }
    }
  }
  tickClock();
  window.setInterval(tickClock, 1000);

  // 4. Alerts & Event Feed Category Filters + Live Client-Side Search
  const feedBtns = document.querySelectorAll(".feed-filter-btn[data-feed-filter]");
  const feedGroups = document.querySelectorAll(".feed-group[data-feed-group]");
  const feedSearch = document.getElementById("feed-search-input");
  let activeFeedCategory = "all";

  function applyFeedFilters() {
    const q = feedSearch ? String(feedSearch.value || "").trim().toLowerCase() : "";
    feedGroups.forEach(function (grp) {
      const catOk = activeFeedCategory === "all" || grp.dataset.feedGroup === activeFeedCategory;
      if (!catOk) {
        grp.hidden = true;
        return;
      }
      const cards = grp.querySelectorAll(".feed-card");
      if (!cards.length) {
        grp.hidden = q.length > 0;
        return;
      }
      let visibleCount = 0;
      cards.forEach(function (card) {
        const hay = (card.dataset.search || card.textContent || "").toLowerCase();
        const match = !q || hay.indexOf(q) !== -1;
        card.hidden = !match;
        if (match) visibleCount++;
      });
      grp.hidden = visibleCount === 0;
    });
  }

  feedBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      activeFeedCategory = btn.dataset.feedFilter || "all";
      feedBtns.forEach(function (b) { b.classList.toggle("active", b === btn); });
      applyFeedFilters();
    });
  });
  if (feedSearch) {
    feedSearch.addEventListener("input", applyFeedFilters);
  }

  // 5. Live Risk Monitor background polling / SSE refresh
  const syncEl = document.getElementById("live-monitor-sync");
  function applyLiveSnapshot(payload) {
    if (!payload || typeof payload !== "object") return;
    if (payload.generated_at) currentGeneratedIso = payload.generated_at;
    const risk = payload.risk || {};
    const avail = !!risk.available;
    const lvl = String(risk.level || "UNAVAILABLE");
    const cls = lvl === "UNAVAILABLE" ? "unavailable" : lvl.toLowerCase();
    const scoreText = (avail && typeof risk.score === "number" && Number.isFinite(risk.score))
      ? Math.round(risk.score) + "/100"
      : "N/A";
    const pill = document.querySelector(".topbar .risk-pill");
    if (pill) {
      pill.className = "risk-pill status-" + cls;
      pill.textContent = lvl + "   " + scoreText;
    }
    const hero = document.getElementById("risk-hero");
    if (hero) {
      hero.className = "panel risk-hero status-" + cls;
    }
    const gaugeNum = document.querySelector(".risk-gauge .gauge-copy b");
    const gaugeLvl = document.querySelector(".risk-gauge .gauge-copy span");
    const gaugeRing = document.querySelector(".risk-gauge .gauge-ring");
    if (gaugeNum) gaugeNum.textContent = (avail && typeof risk.score === "number") ? String(Math.round(risk.score)) : "N/A";
    if (gaugeLvl) gaugeLvl.textContent = lvl;
    if (gaugeRing) gaugeRing.style.setProperty("--score", String((avail && typeof risk.score === "number") ? Math.round(risk.score) : 0));

    if (syncEl) {
      const t = new Date().toISOString().slice(11, 19);
      syncEl.textContent = "Synced " + t + " UTC";
    }
    tickClock();
  }

  const isStatic = document.body && document.body.dataset && document.body.dataset.staticMode === "true";
  const initialGeneratedIso = currentGeneratedIso;
  const initialRunId = (document.body && document.body.dataset) ? (document.body.dataset.runId || "") : "";
  const refreshBtn = document.getElementById("refresh-now");
  const rebuildLink = document.getElementById("rebuild-workflow-link");
  let awaitingRebuild = false;

  function cacheBustReload(versionTag) {
    try {
      const url = new URL(window.location.href);
      url.searchParams.set("v", versionTag || String(Date.now()));
      window.location.replace(url.toString());
    } catch (_) {
      window.location.reload();
    }
  }

  function checkStaticUpdate() {
    return fetch("./data/dashboard.json?t=" + Date.now(), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d) return;
        const hasNewGen = !!(d.generated_at && d.generated_at !== initialGeneratedIso);
        const hasNewRun = !!(d.run_id && initialRunId && d.run_id !== initialRunId);
        if (hasNewGen || hasNewRun) {
          if (awaitingRebuild) {
            cacheBustReload(d.generated_at || d.run_id || String(Date.now()));
            return;
          }
          applyLiveSnapshot(d);
          if (refreshBtn) {
            refreshBtn.classList.add("update-available");
            refreshBtn.dataset.nextVersion = d.generated_at || d.run_id || "";
            refreshBtn.textContent = "Load New Snapshot";
          }
          if (syncEl) syncEl.textContent = "New run published — click Load New Snapshot";
        } else if (syncEl && !awaitingRebuild) {
          syncEl.textContent = "Checked " + new Date().toISOString().slice(11, 19) + " UTC";
        }
      })
      .catch(function () {});
  }

  if (isStatic) {
    if (rebuildLink) {
      rebuildLink.addEventListener("click", function () {
        awaitingRebuild = true;
        if (syncEl) {
          syncEl.textContent = "Waiting for GitHub Pages rebuild — will auto-reload when published...";
        }
        window.setTimeout(checkStaticUpdate, 20000);
      });
    }
    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState === "visible" && awaitingRebuild) {
        checkStaticUpdate();
      }
    });
    // Immediate background check against no-store JSON to bypass 10m GitHub Pages CDN HTML cache
    window.setTimeout(function () {
      fetch("./data/dashboard.json?t=" + Date.now(), { cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d) return;
          const hasNewGen = !!(d.generated_at && d.generated_at !== initialGeneratedIso);
          const hasNewRun = !!(d.run_id && initialRunId && d.run_id !== initialRunId);
          if (hasNewGen || hasNewRun) {
            const ver = d.generated_at || d.run_id || "";
            const bustKey = "smc-autobust:" + ver;
            let alreadyBusted = false;
            try { alreadyBusted = window.sessionStorage.getItem(bustKey) === "1"; } catch (_) {}
            if (!alreadyBusted) {
              try { window.sessionStorage.setItem(bustKey, "1"); } catch (_) {}
              cacheBustReload(ver);
            } else {
              applyLiveSnapshot(d);
            }
          }
        })
        .catch(function () {});
    }, 1200);
    window.setInterval(checkStaticUpdate, 60000);
  } else {
    window.addEventListener("smc-snapshot-published", function () {
      fetch("/api/v1/snapshots/latest", { cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) { if (d) applyLiveSnapshot(d); })
        .catch(function () {});
    });
  }

  // 6. Clean View Tabs + Section Deep-Linking
  const tabBtns = document.querySelectorAll(".view-tab-btn[data-tab]");
  const viewGroups = document.querySelectorAll("[data-view-group]");

  function selectTab(tabName) {
    const active = tabName || "overview";
    const isWall = active === "wall";
    document.body.classList.toggle("situation-room-mode", isWall);
    viewGroups.forEach(function (el) {
      const grp = el.dataset.viewGroup || "overview";
      let show = active === "all" || grp === active;
      if (isWall) {
        show = grp === "overview" || el.id === "forecast-outlook";
      }
      el.classList.toggle("tab-hidden", !show);
    });
    tabBtns.forEach(function (btn) {
      const match = (btn.dataset.tab || "") === active;
      btn.classList.toggle("active", match);
      btn.setAttribute("aria-selected", match ? "true" : "false");
    });
    window.dispatchEvent(new CustomEvent("smc-layout-changed", { detail: { tab: active } }));
    window.dispatchEvent(new Event("resize"));
  }
  window.SMCSelectTab = selectTab;

  // Card-level grouped imagery deck sub-tabs (wavelength / instrument switcher)
  document.querySelectorAll(".deck-tab-btn[data-deck-target]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const card = btn.closest(".deck-card");
      if (!card) return;
      card.querySelectorAll(".deck-tab-btn").forEach(function (b) {
        const isMe = b === btn;
        b.classList.toggle("active", isMe);
        b.setAttribute("aria-pressed", isMe ? "true" : "false");
      });
      const img = card.querySelector(".deck-img");
      const openBtn = card.querySelector(".deck-open-btn");
      const metaEl = card.querySelector(".deck-meta");
      const capEl = card.querySelector(".deck-caption");
      const titleEl = card.querySelector(".deck-title");
      const src = btn.dataset.src || "";
      const title = btn.dataset.title || "";
      const meta = btn.dataset.meta || "";
      const caption = btn.dataset.caption || "";
      if (img && src) {
        img.src = src;
        img.alt = title;
      }
      if (titleEl && title) titleEl.textContent = title;
      if (metaEl && meta) metaEl.textContent = meta;
      if (capEl && caption) capEl.textContent = caption;
      if (openBtn) {
        openBtn.dataset.src = src;
        openBtn.dataset.title = title;
        openBtn.dataset.meta = meta;
      }
    });
  });

  if (tabBtns.length && viewGroups.length) {
    tabBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        selectTab(btn.dataset.tab || "overview");
      });
    });
    document.querySelectorAll("[data-switch-tab]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const tgt = btn.dataset.switchTab || "overview";
        selectTab(tgt);
        window.scrollTo({ top: 0, behavior: "smooth" });
      });
    });
    document.addEventListener("click", function (ev) {
      const link = ev.target && ev.target.closest ? ev.target.closest('a[href^="#"]') : null;
      if (!link) return;
      const hash = link.getAttribute("href");
      if (!hash || hash === "#") return;
      const targetEl = document.querySelector(hash);
      if (!targetEl) return;
      const grpEl = targetEl.closest ? targetEl.closest("[data-view-group]") : null;
      if (grpEl && grpEl.dataset && grpEl.dataset.viewGroup) {
        selectTab(grpEl.dataset.viewGroup);
      }
    });

    const initHash = window.location.hash || "";
    const initTarget = initHash && initHash.length > 1 ? document.querySelector(initHash) : null;
    const initGroupEl = initTarget && initTarget.closest ? initTarget.closest("[data-view-group]") : null;
    if (initGroupEl && initGroupEl.dataset && initGroupEl.dataset.viewGroup) {
      selectTab(initGroupEl.dataset.viewGroup);
      window.setTimeout(function () { initTarget.scrollIntoView(); }, 60);
    } else {
      selectTab("overview");
    }
  }
})();
