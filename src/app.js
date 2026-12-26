/* Airy Modern — Interactive UI & Offline Preview Support (Zero Dependencies) */
(function () {
  "use strict";

  var DATA = window.__SITE_DATA__ || {};
  var IS_PREVIEW = document.body && document.body.getAttribute("data-preview") === "1";

  // Safe storage wrapper (works under opaque-origin CSP sandboxes)
  function getStored(key) {
    try { return window.localStorage.getItem(key); } catch (_) { return null; }
  }
  function setStored(key, val) {
    try { window.localStorage.setItem(key, val); } catch (_) {}
  }

  // Resolve image src (supports deduplicated data URIs in preview.html)
  function resolveImg(name) {
    if (!name) return "";
    if (IS_PREVIEW && window.__IMG_ASSETS__ && window.__IMG_ASSETS__[name]) {
      return window.__IMG_ASSETS__[name];
    }
    var prefix = document.body.getAttribute("data-asset-prefix") || "/assets/img/";
    return prefix + name;
  }

  // Hydrate deduplicated preview images once
  function hydratePreviewImages() {
    if (!IS_PREVIEW || !window.__IMG_ASSETS__) return;
    var imgs = document.querySelectorAll("img[data-asset]");
    for (var i = 0; i < imgs.length; i++) {
      var key = imgs[i].getAttribute("data-asset");
      if (key && window.__IMG_ASSETS__[key] && !imgs[i].getAttribute("src")) {
        imgs[i].setAttribute("src", window.__IMG_ASSETS__[key]);
      }
    }
  }

  // Toast helper
  var toastTimer = null;
  function showToast(msg) {
    var el = document.getElementById("site-toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove("show"); }, 2200);
  }

  // Copy text helper
  function copyText(text, okMsg) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        showToast(okMsg || "Copied to clipboard");
      }).catch(function () { fallbackCopy(text, okMsg); });
    } else {
      fallbackCopy(text, okMsg);
    }
  }
  function fallbackCopy(text, okMsg) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); showToast(okMsg || "Copied to clipboard"); } catch (_) {}
    document.body.removeChild(ta);
  }

  // 1. Theme (light | dark | system) with live prefers-color-scheme tracking
  var mql = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  var themeMode = getStored("pl_theme") || "system";

  function applyTheme(mode) {
    themeMode = mode;
    var resolved = mode === "system" ? (mql && mql.matches ? "dark" : "light") : mode;
    document.documentElement.setAttribute("data-theme", resolved);
    document.documentElement.setAttribute("data-theme-mode", mode);
    var btns = document.querySelectorAll(".js-theme-toggle");
    var icons = DATA.icons || {};
    var iconSvg = mode === "dark" ? (icons.moon || "") : (mode === "light" ? (icons.sun || "") : (icons.system || icons.moon || ""));
    var label = mode === "dark" ? "Theme: Dark (click to switch to System)"
      : (mode === "light" ? "Theme: Light (click to switch to Dark)"
      : "Theme: System (click to switch to Light)");
    for (var i = 0; i < btns.length; i++) {
      btns[i].setAttribute("aria-label", label);
      btns[i].setAttribute("title", label);
      if (iconSvg) btns[i].innerHTML = iconSvg;
    }
  }

  if (mql) {
    var onSchemeChange = function () {
      if (themeMode === "system") applyTheme("system");
    };
    if (mql.addEventListener) mql.addEventListener("change", onSchemeChange);
    else if (mql.addListener) mql.addListener(onSchemeChange);
  }

  // 2. Date-aware Upcoming badges & Footer year
  function applyDateAware() {
    var now = new Date();
    var yr = Math.max(2026, now.getFullYear());
    var yrs = document.querySelectorAll(".js-footer-year");
    for (var i = 0; i < yrs.length; i++) {
      yrs[i].textContent = String(yr);
    }
    var badges = document.querySelectorAll("[data-iso-end]");
    for (var j = 0; j < badges.length; j++) {
      var iso = badges[j].getAttribute("data-iso-end");
      if (iso) {
        var end = new Date(iso + "T23:59:59");
        if (!isNaN(end.getTime()) && now > end) {
          badges[j].setAttribute("hidden", "");
        } else {
          badges[j].removeAttribute("hidden");
        }
      }
    }
  }

  // 3. Modal Accessibility Manager
  var activeModal = null;
  var lastTrigger = null;

  function openModal(id, trigger) {
    var el = document.getElementById(id);
    if (!el) return;
    if (activeModal && activeModal !== el) closeModal();
    lastTrigger = trigger || document.activeElement;
    el.removeAttribute("hidden");
    activeModal = el;
    document.body.style.overflow = "hidden";
    var focusTarget = el.querySelector("input");
    if (!focusTarget) focusTarget = el.querySelector(".modal-panel");
    if (focusTarget) setTimeout(function () { focusTarget.focus(); }, 15);
  }

  function closeModal() {
    if (!activeModal) return;
    activeModal.setAttribute("hidden", "");
    activeModal = null;
    document.body.style.overflow = "";
    if (lastTrigger && typeof lastTrigger.focus === "function") {
      try { lastTrigger.focus(); } catch (_) {}
    }
    lastTrigger = null;
  }

  // 4. Release Detail Modal + Edition Stepper
  var releaseList = DATA.releases || [];
  var groupList = DATA.release_groups || [];
  var releaseById = {};
  var groupById = {};
  releaseList.forEach(function (r) { releaseById[r.id] = r; });
  groupList.forEach(function (g) { groupById[g.id] = g; });

  function renderReleaseModal(groupId, editionId) {
    var group = groupById[groupId];
    if (!group) return;
    var edId = editionId && releaseById[editionId] ? editionId : group.editions[0];
    var rel = releaseById[edId];
    if (!rel) return;

    var banner = document.getElementById("rel-modal-img");
    var stepper = document.getElementById("rel-modal-stepper");
    var titleEl = document.getElementById("rel-modal-title");
    var metaEl = document.getElementById("rel-modal-meta");
    var badgeEl = document.getElementById("rel-modal-badge");
    var descEl = document.getElementById("rel-modal-desc");
    var linksEl = document.getElementById("rel-modal-links");
    var navEl = document.getElementById("rel-modal-nav");

    if (banner) {
      banner.src = resolveImg(rel.image);
      banner.alt = rel.name;
    }

    if (stepper) {
      stepper.innerHTML = "";
      if (group.editions.length > 1) {
        stepper.removeAttribute("hidden");
        group.editions.forEach(function (id) {
          var item = releaseById[id];
          if (!item) return;
          var btn = document.createElement("button");
          btn.type = "button";
          btn.setAttribute("role", "tab");
          btn.setAttribute("aria-selected", id === edId ? "true" : "false");
          btn.textContent = item.short_label || item.name;
          btn.addEventListener("click", function () {
            renderReleaseModal(groupId, id);
          });
          stepper.appendChild(btn);
        });
      } else {
        stepper.setAttribute("hidden", "");
      }
    }

    if (titleEl) titleEl.textContent = rel.name;
    if (metaEl) {
      var parts = [rel.subtitle, rel.date, rel.role, rel.org].filter(Boolean);
      metaEl.textContent = parts.join(" · ");
    }
    if (badgeEl) {
      if (rel.badge) {
        badgeEl.removeAttribute("hidden");
        badgeEl.innerHTML = '<span class="badge badge--honor"></span>';
        badgeEl.firstChild.textContent = rel.badge;
      } else {
        badgeEl.setAttribute("hidden", "");
        badgeEl.innerHTML = "";
      }
    }
    if (descEl) descEl.textContent = rel.summary;
    if (linksEl) {
      linksEl.innerHTML = "";
      (rel.links || []).forEach(function (lk) {
        var a = document.createElement("a");
        a.href = lk.url;
        a.target = "_blank";
        a.rel = "noopener";
        a.className = lk.primary ? "btn btn--solid" : "btn";
        a.textContent = lk.label;
        linksEl.appendChild(a);
      });
    }
    if (navEl) {
      navEl.innerHTML = "";
      var idx = groupList.findIndex(function (g) { return g.id === groupId; });
      var prevG = groupList[(idx - 1 + groupList.length) % groupList.length];
      var nextG = groupList[(idx + 1) % groupList.length];
      var icons = DATA.icons || {};

      var prevBtn = document.createElement("button");
      prevBtn.type = "button";
      prevBtn.className = "modal-nav-btn";
      prevBtn.innerHTML = (icons.chevron_left || "&lt;") + "<span></span>";
      prevBtn.querySelector("span").textContent = prevG.name;
      prevBtn.addEventListener("click", function () { renderReleaseModal(prevG.id, prevG.editions[0]); });

      var nextBtn = document.createElement("button");
      nextBtn.type = "button";
      nextBtn.className = "modal-nav-btn";
      nextBtn.innerHTML = "<span></span>" + (icons.chevron_right || "&gt;");
      nextBtn.querySelector("span").textContent = nextG.name;
      nextBtn.addEventListener("click", function () { renderReleaseModal(nextG.id, nextG.editions[0]); });

      navEl.appendChild(prevBtn);
      navEl.appendChild(nextBtn);
    }
  }

  function openRelease(groupOrRelId, trigger) {
    if (groupById[groupOrRelId]) {
      renderReleaseModal(groupOrRelId, groupById[groupOrRelId].editions[0]);
      openModal("release-modal", trigger);
    } else if (releaseById[groupOrRelId]) {
      var rel = releaseById[groupOrRelId];
      renderReleaseModal(rel.group_id, rel.id);
      openModal("release-modal", trigger);
    }
  }

  // 5. BibTeX Cite Modal
  var currentBib = { text: "", filename: "citation.bib" };
  function openCiteModal(bibKey, trigger) {
    var bibs = DATA.bibtex || {};
    var entry = bibs[bibKey];
    if (!entry) return;
    currentBib.text = entry.bibtex;
    currentBib.filename = (entry.slug || bibKey) + ".bib";
    var titleEl = document.getElementById("cite-modal-title");
    var codeEl = document.getElementById("cite-modal-code");
    if (titleEl) titleEl.textContent = entry.title || "Cite";
    if (codeEl) codeEl.textContent = entry.bibtex;
    openModal("cite-modal", trigger);
  }

  // 6. Tutorial Contents Modal (used on Home cards)
  function openContentsModal(trackId, trigger) {
    var tracks = DATA.tutorial_tracks || [];
    var series = DATA.tutorial_series || [];
    var tr = tracks.find(function (t) { return t.id === trackId; });
    var sr = series.find(function (s) { return s.track_id === trackId; });
    if (!tr) return;
    var banner = document.getElementById("contents-modal-banner");
    var titleEl = document.getElementById("contents-modal-title");
    var descEl = document.getElementById("contents-modal-desc");
    var listEl = document.getElementById("contents-modal-list");
    if (banner && sr) {
      banner.innerHTML =
        '<img class="tut-img-light" src="' + resolveImg(sr.cover_light) + '" alt="' + sr.title + '">' +
        '<img class="tut-img-dark" src="' + resolveImg(sr.cover_dark) + '" alt="' + sr.title + '">';
    }
    if (titleEl) titleEl.textContent = sr ? sr.title : tr.label;
    if (descEl) descEl.textContent = tr.description;
    if (listEl) {
      listEl.innerHTML = "";
      tr.entries.forEach(function (e) {
        var row = document.createElement("div");
        row.className = "nb-row";
        row.innerHTML =
          '<div class="nb-left"><span class="nb-code"></span><a class="nb-title" target="_blank" rel="noopener"></a></div>' +
          '<span class="nb-tag"></span>';
        row.querySelector(".nb-code").textContent = e.code;
        var a = row.querySelector(".nb-title");
        a.href = e.url;
        a.textContent = e.title;
        row.querySelector(".nb-tag").textContent = e.tag;
        listEl.appendChild(row);
      });
    }
    openModal("contents-modal", trigger);
  }

  // 7. Global Search Modal
  function initSearch() {
    var input = document.getElementById("global-search-input");
    var results = document.getElementById("global-search-results");
    if (!input || !results) return;
    var index = DATA.search || [];

    function renderHits(q) {
      var term = (q || "").trim().toLowerCase();
      var matches = [];
      if (!term) {
        matches = index.slice(0, 12);
      } else {
        var tokens = term.split(/\s+/);
        for (var i = 0; i < index.length; i++) {
          var hay = (index[i].t + " " + index[i].s + " " + (index[i].k || "")).toLowerCase();
          var ok = true;
          for (var j = 0; j < tokens.length; j++) {
            if (hay.indexOf(tokens[j]) === -1) { ok = false; break; }
          }
          if (ok) matches.push(index[i]);
          if (matches.length >= 40) break;
        }
      }

      results.innerHTML = "";
      if (!matches.length) {
        var empty = document.createElement("div");
        empty.className = "search-empty";
        empty.textContent = 'No matches for "' + q + '".';
        results.appendChild(empty);
        return;
      }

      var groups = {};
      var order = [];
      matches.forEach(function (m) {
        if (!groups[m.c]) { groups[m.c] = []; order.push(m.c); }
        groups[m.c].push(m);
      });

      order.forEach(function (cat) {
        var lbl = document.createElement("div");
        lbl.className = "search-group-label";
        lbl.textContent = cat;
        results.appendChild(lbl);
        groups[cat].forEach(function (item) {
          var a = document.createElement("a");
          a.className = "search-hit";
          if (IS_PREVIEW && item.u && item.u.indexOf("/") === 0 && item.u.indexOf("/media/") !== 0) {
            a.href = "#" + item.u;
          } else {
            a.href = item.u;
          }
          if (item.ext) { a.target = "_blank"; a.rel = "noopener"; }
          a.innerHTML = '<div><div class="search-hit-title"></div><div class="search-hit-sub"></div></div>';
          a.querySelector(".search-hit-title").textContent = item.t;
          a.querySelector(".search-hit-sub").textContent = item.s;
          a.addEventListener("click", function () { closeModal(); });
          results.appendChild(a);
        });
      });
    }

    input.addEventListener("input", function () { renderHits(input.value); });
    renderHits("");
  }

  // 8. Page-specific filters
  function initHomeReleasesFilter() {
    var wrap = document.querySelector("[data-home-releases]");
    if (!wrap) return;
    var pills = wrap.querySelectorAll(".js-home-rel-filter");
    var cards = wrap.querySelectorAll("[data-home-rel-card]");
    function setFilter(cat) {
      pills.forEach(function (p) {
        p.setAttribute("aria-pressed", p.getAttribute("data-cat") === cat ? "true" : "false");
      });
      cards.forEach(function (c) {
        var featured = c.getAttribute("data-featured") === "1";
        var cats = (c.getAttribute("data-cat") || "").split(/\s+/);
        var show = cat === "featured" ? featured : (cats.indexOf(cat) !== -1);
        c.hidden = !show;
      });
    }
    pills.forEach(function (p) {
      p.addEventListener("click", function () { setFilter(p.getAttribute("data-cat")); });
    });
  }

  function initModelsPage() {
    var root = document.querySelector("[data-models-page]");
    if (!root) return;
    var cat = "all";
    var view = "grouped";
    var catBtns = root.querySelectorAll(".js-model-cat");
    var viewBtns = root.querySelectorAll(".js-model-view");
    var panes = root.querySelectorAll("[data-model-pane]");

    function render() {
      catBtns.forEach(function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-cat") === cat ? "true" : "false");
      });
      viewBtns.forEach(function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-view") === view ? "true" : "false");
      });
      panes.forEach(function (pane) {
        var isActive = pane.getAttribute("data-model-pane") === view;
        pane.hidden = !isActive;
        if (isActive) {
          var items = pane.querySelectorAll("[data-cat]");
          items.forEach(function (it) {
            var cats = (it.getAttribute("data-cat") || "").split(/\s+/);
            it.hidden = (cat !== "all" && cats.indexOf(cat) === -1);
          });
        }
      });
    }

    catBtns.forEach(function (b) {
      b.addEventListener("click", function () { cat = b.getAttribute("data-cat"); render(); });
    });
    viewBtns.forEach(function (b) {
      b.addEventListener("click", function () { view = b.getAttribute("data-view"); render(); });
    });
    render();
  }

  function initPublicationsPage() {
    var root = document.querySelector("[data-pubs-page]");
    if (!root) return;
    var qInput = root.querySelector(".js-pub-search");
    var scopeBtns = root.querySelectorAll(".js-pub-scope");
    var kindSel = root.querySelector(".js-pub-kind");
    var topicSel = root.querySelector(".js-pub-topic");
    var yearSel = root.querySelector(".js-pub-year");
    var groupBtn = root.querySelector(".js-pub-group");
    var countEl = root.querySelector(".js-pub-count");
    var copyAllBtn = root.querySelector(".js-copy-all-bib");

    var scope = "all";
    var grouped = true;

    function update() {
      var q = (qInput ? qInput.value : "").trim().toLowerCase();
      var kind = kindSel ? kindSel.value : "all";
      var topic = topicSel ? topicSel.value : "all";
      var yr = yearSel ? yearSel.value : "all";
      var cards = root.querySelectorAll("[data-pub-card]");
      var visible = 0;

      cards.forEach(function (c) {
        var ok = true;
        if (scope === "selected" && c.getAttribute("data-selected") !== "1") ok = false;
        if (kind !== "all" && c.getAttribute("data-kind") !== kind) ok = false;
        if (topic !== "all" && (c.getAttribute("data-topics") || "").indexOf(topic) === -1) ok = false;
        if (yr !== "all" && c.getAttribute("data-year") !== yr) ok = false;
        if (q && (c.getAttribute("data-search") || "").indexOf(q) === -1) ok = false;
        c.hidden = !ok;
        if (ok) visible++;
      });

      var headings = root.querySelectorAll("[data-pub-year-head]");
      headings.forEach(function (h) {
        var y = h.getAttribute("data-pub-year-head");
        var section = root.querySelector('[data-pub-year-list="' + y + '"]');
        var n = section ? section.querySelectorAll("[data-pub-card]:not([hidden])").length : 0;
        var cnt = h.querySelector(".year-count");
        if (cnt) cnt.textContent = String(n);
        h.hidden = (!grouped || n === 0);
        if (section) section.hidden = (n === 0);
      });

      if (countEl) countEl.textContent = "Showing " + visible + " of " + cards.length + " publications";
      if (groupBtn) groupBtn.setAttribute("aria-pressed", grouped ? "true" : "false");
      scopeBtns.forEach(function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-scope") === scope ? "true" : "false");
      });
    }

    if (qInput) qInput.addEventListener("input", update);
    if (kindSel) kindSel.addEventListener("change", update);
    if (topicSel) topicSel.addEventListener("change", update);
    if (yearSel) yearSel.addEventListener("change", update);
    if (groupBtn) groupBtn.addEventListener("click", function () { grouped = !grouped; update(); });
    scopeBtns.forEach(function (b) {
      b.addEventListener("click", function () { scope = b.getAttribute("data-scope"); update(); });
    });

    if (copyAllBtn) {
      copyAllBtn.addEventListener("click", function () {
        var bibs = DATA.bibtex || {};
        var cards = root.querySelectorAll("[data-pub-card]:not([hidden])");
        var out = [];
        cards.forEach(function (c) {
          var slug = c.getAttribute("data-slug");
          if (slug && bibs[slug]) out.push(bibs[slug].bibtex);
        });
        copyText(out.join("\n\n"), "Copied " + out.length + " BibTeX entries");
      });
    }
    update();
  }

  function initTutorialsPage() {
    var root = document.querySelector("[data-tutorials-page]");
    if (!root) return;
    var tabBtns = root.querySelectorAll(".js-track-tab");
    var panes = root.querySelectorAll("[data-track-pane]");
    var searchInput = root.querySelector(".js-nb-search");
    var browseBtns = root.querySelectorAll(".js-browse-track");
    var activeTrack = tabBtns.length ? tabBtns[0].getAttribute("data-track") : "";

    function render() {
      var q = (searchInput ? searchInput.value : "").trim().toLowerCase();
      tabBtns.forEach(function (b) {
        b.setAttribute("aria-pressed", (!q && b.getAttribute("data-track") === activeTrack) ? "true" : "false");
      });
      panes.forEach(function (p) {
        var tId = p.getAttribute("data-track-pane");
        var rows = p.querySelectorAll("[data-nb-row]");
        var matched = 0;
        rows.forEach(function (r) {
          var ok = !q || (r.getAttribute("data-search") || "").indexOf(q) !== -1;
          r.hidden = !ok;
          if (ok) matched++;
        });
        if (q) {
          p.hidden = (matched === 0);
        } else {
          p.hidden = (tId !== activeTrack);
        }
      });
    }

    tabBtns.forEach(function (b) {
      b.addEventListener("click", function () {
        activeTrack = b.getAttribute("data-track");
        if (searchInput) searchInput.value = "";
        render();
      });
    });
    if (searchInput) searchInput.addEventListener("input", render);
    browseBtns.forEach(function (b) {
      b.addEventListener("click", function () {
        activeTrack = b.getAttribute("data-track");
        if (searchInput) searchInput.value = "";
        render();
        var exp = root.querySelector("#notebook-explorer");
        if (exp) exp.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });
    render();
  }

  function initTalksPage() {
    var root = document.querySelector("[data-talks-page]");
    if (!root) return;
    var btns = root.querySelectorAll(".js-talk-filter");
    var countEl = root.querySelector(".js-talk-count");
    var mode = "all";

    function render() {
      var cards = root.querySelectorAll("[data-talk-card]");
      var visible = 0;
      cards.forEach(function (c) {
        var ok = mode === "all"
          || (mode === "selected" && c.getAttribute("data-selected") === "1")
          || (mode === "video" && c.getAttribute("data-video") === "1")
          || (mode === "slides" && c.getAttribute("data-slides") === "1");
        c.hidden = !ok;
        if (ok) visible++;
      });
      root.querySelectorAll("[data-talk-year-head]").forEach(function (h) {
        var y = h.getAttribute("data-talk-year-head");
        var sec = root.querySelector('[data-talk-year-list="' + y + '"]');
        var n = sec ? sec.querySelectorAll("[data-talk-card]:not([hidden])").length : 0;
        var cnt = h.querySelector(".year-count");
        if (cnt) cnt.textContent = String(n);
        h.hidden = (n === 0);
        if (sec) sec.hidden = (n === 0);
      });
      if (countEl) countEl.textContent = "Showing " + visible + " of " + cards.length;
      btns.forEach(function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-filter") === mode ? "true" : "false");
      });
    }

    btns.forEach(function (b) {
      b.addEventListener("click", function () { mode = b.getAttribute("data-filter"); render(); });
    });
    render();
  }

  function initNewsPage() {
    var root = document.querySelector("[data-news-page]");
    if (!root) return;
    var btns = root.querySelectorAll(".js-news-year");
    var yr = "all";
    function render() {
      btns.forEach(function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-year") === yr ? "true" : "false");
      });
      root.querySelectorAll("[data-news-group]").forEach(function (g) {
        g.hidden = (yr !== "all" && g.getAttribute("data-news-group") !== yr);
      });
    }
    btns.forEach(function (b) {
      b.addEventListener("click", function () { yr = b.getAttribute("data-year"); render(); });
    });
    render();
  }

  // 9. Deep links (#rel-*, #pub-*, #talk-*)
  function handleDeepHash(hashStr) {
    var h = (hashStr || window.location.hash || "").replace(/^#/, "");
    if (!h) return;
    // Strip preview route prefix if present (e.g. /models/#rel-nano-banana-pro)
    var innerHash = h;
    if (h.indexOf("#") !== -1) {
      innerHash = h.split("#").pop();
    }
    if (innerHash.indexOf("rel-") === 0) {
      var id = innerHash.slice(4);
      openRelease(id);
    } else if (innerHash.indexOf("pub-") === 0 || innerHash.indexOf("talk-") === 0) {
      var target = document.getElementById(innerHash);
      if (target) {
        target.scrollIntoView({ behavior: "smooth", block: "center" });
        target.classList.add("is-highlighted");
        setTimeout(function () { target.classList.remove("is-highlighted"); }, 2600);
      }
    }
  }

  // 10. Offline preview SPA router
  function initPreviewRouter() {
    if (!IS_PREVIEW) return;
    var views = document.querySelectorAll(".preview-view");
    var validRoutes = {};
    views.forEach(function (v) { validRoutes[v.getAttribute("data-route")] = v; });

    function parseHash() {
      var raw = (window.location.hash || "#/").replace(/^#/, "");
      var parts = raw.split("#");
      var route = parts[0] || "/";
      if (route[0] !== "/") route = "/" + route;
      if (route !== "/" && route !== "/404" && route.slice(-1) !== "/") route += "/";
      var anchor = parts[1] || "";
      return { route: route, anchor: anchor };
    }

    function navigate() {
      var parsed = parseHash();
      var route = validRoutes[parsed.route] ? parsed.route : "/404";
      views.forEach(function (v) {
        v.classList.toggle("active", v.getAttribute("data-route") === route);
      });
      // Update active nav pills
      document.querySelectorAll(".nav-links a, .mobile-drawer a").forEach(function (a) {
        var r = a.getAttribute("data-nav-route");
        if (r && r === route) a.setAttribute("aria-current", "page");
        else a.removeAttribute("aria-current");
      });
      var drawer = document.getElementById("mobile-drawer");
      if (drawer) drawer.classList.remove("open");
      if (parsed.anchor) {
        setTimeout(function () { handleDeepHash("#" + parsed.anchor); }, 40);
      } else {
        window.scrollTo(0, 0);
      }
    }

    window.addEventListener("hashchange", navigate);
    navigate();
  }

  // Global delegated event listeners
  function bindGlobalEvents() {
    document.addEventListener("click", function (e) {
      var t = e.target;

      // Theme toggle
      var themeBtn = t.closest(".js-theme-toggle");
      if (themeBtn) {
        var next = themeMode === "light" ? "dark" : (themeMode === "dark" ? "system" : "light");
        setStored("pl_theme", next);
        applyTheme(next);
        return;
      }

      // Mobile menu
      var menuBtn = t.closest(".js-mobile-menu");
      if (menuBtn) {
        var drawer = document.getElementById("mobile-drawer");
        if (drawer) {
          var isOpen = drawer.classList.toggle("open");
          menuBtn.setAttribute("aria-expanded", isOpen ? "true" : "false");
        }
        return;
      }

      // Open global search
      var searchBtn = t.closest(".js-open-search");
      if (searchBtn) {
        openModal("search-modal", searchBtn);
        return;
      }

      // Open release modal
      var relTrigger = t.closest("[data-open-release]");
      if (relTrigger && !t.closest("a")) {
        openRelease(relTrigger.getAttribute("data-open-release"), relTrigger);
        return;
      }

      // Open BibTeX cite modal
      var citeBtn = t.closest("[data-cite-key]");
      if (citeBtn) {
        openCiteModal(citeBtn.getAttribute("data-cite-key"), citeBtn);
        return;
      }

      // Open tutorial contents modal (Home)
      var contentsBtn = t.closest("[data-open-contents]");
      if (contentsBtn) {
        openContentsModal(contentsBtn.getAttribute("data-open-contents"), contentsBtn);
        return;
      }

      // Abstract inline toggle
      var absBtn = t.closest(".js-toggle-abs");
      if (absBtn) {
        var targetId = absBtn.getAttribute("aria-controls");
        var box = document.getElementById(targetId);
        if (box) {
          var expanded = absBtn.getAttribute("aria-expanded") === "true";
          absBtn.setAttribute("aria-expanded", expanded ? "false" : "true");
          if (expanded) box.setAttribute("hidden", "");
          else box.removeAttribute("hidden");
        }
        return;
      }

      // Earlier roles toggle
      var olderBtn = t.closest(".js-toggle-older-roles");
      if (olderBtn) {
        var wrap = document.getElementById("earlier-roles-wrap");
        if (wrap) {
          var isExp = olderBtn.getAttribute("aria-expanded") === "true";
          olderBtn.setAttribute("aria-expanded", isExp ? "false" : "true");
          if (isExp) {
            wrap.setAttribute("hidden", "");
            olderBtn.textContent = "Show 4 earlier roles (2016–2019)";
          } else {
            wrap.removeAttribute("hidden");
            olderBtn.textContent = "Hide earlier roles";
          }
        }
        return;
      }

      // Print CV
      var printBtn = t.closest(".js-print-cv");
      if (printBtn) {
        window.print();
        return;
      }

      // Copy BibTeX inside modal
      if (t.closest("#cite-copy-btn")) {
        copyText(currentBib.text, "BibTeX copied");
        return;
      }

      // Download BibTeX inside modal
      if (t.closest("#cite-download-btn")) {
        var blob = new Blob([currentBib.text + "\n"], { type: "application/x-bibtex;charset=utf-8" });
        var url = URL.createObjectURL(blob);
        var a = document.createElement("a");
        a.href = url;
        a.download = currentBib.filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        setTimeout(function () { URL.revokeObjectURL(url); }, 500);
        return;
      }

      // Close modal button or backdrop click
      if (t.closest(".js-close-modal") || (t.classList && t.classList.contains("modal-backdrop"))) {
        closeModal();
        return;
      }
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && activeModal) {
        closeModal();
        return;
      }
      if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test((document.activeElement || {}).tagName))) {
        e.preventDefault();
        openModal("search-modal");
      }
    });
  }

  function boot() {
    hydratePreviewImages();
    applyTheme(themeMode);
    applyDateAware();
    initSearch();
    initHomeReleasesFilter();
    initModelsPage();
    initPublicationsPage();
    initTutorialsPage();
    initTalksPage();
    initNewsPage();
    bindGlobalEvents();
    if (IS_PREVIEW) {
      initPreviewRouter();
    } else if (window.location.hash) {
      setTimeout(function () { handleDeepHash(window.location.hash); }, 60);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
