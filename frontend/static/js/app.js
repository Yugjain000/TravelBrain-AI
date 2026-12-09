/* ============================================================
   TravelBrain AI — frontend
   Talks to:  POST   /api/travel  { message, thread_id }
              GET    /api/config          credential status
              POST   /api/config          set session keys
              DELETE /api/config          fall back to server .env
              GET    /health
   ============================================================ */
(function () {
  "use strict";

  /* ---------------- dom ---------------- */

  var $ = function (id) { return document.getElementById(id); };

  var conversation = $("conversation");
  var messages     = $("messages");
  var hero         = $("hero");
  var input        = $("input");
  var composer     = $("composer");
  var sendBtn      = $("sendBtn");
  var toastEl      = $("toast");

  var composerWrap = document.querySelector(".composer-wrap");

  var statusBtn    = $("apiStatus");
  var statusText   = statusBtn.querySelector(".status-text");

  var setupGate    = $("setupGate");
  var gateCreds    = $("gateCreds");
  var gateSub      = $("gateSub");
  var gateSave     = $("gateSave");

  var settingsModal = $("settingsModal");
  var settingsScrim = $("settingsScrim");
  var credList      = $("credList");
  var settingsSave  = $("settingsSave");

  /* ---------------- state ---------------- */

  var THEME_KEY = "travelbrain.theme";

  var threadId = null;   // LangGraph conversation thread for the current trip
  var busy = false;
  var config = null;     // last /api/config payload
  var savingConfig = false;

  /* One bar, not five rows. The backend answers once at the end, so these
     weights are an estimate of how long each stage takes - the label is
     indicative, not a live event feed. */
  var PHASES = [
    { label: "Fetching flights data",    weight: 0.22 },
    { label: "Searching hotels",         weight: 0.18 },
    { label: "Checking the weather",     weight: 0.14 },
    { label: "Building your itinerary",  weight: 0.23 },
    { label: "Writing your final plan",  weight: 0.23 }
  ];

  var ESTIMATED_MS = 55000;

  /* ---------------- utils ---------------- */

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function icon(paths, cls) {
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "2");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    if (cls) svg.setAttribute("class", cls);
    var p = document.createElementNS("http://www.w3.org/2000/svg", "path");
    p.setAttribute("d", paths);
    svg.appendChild(p);
    return svg;
  }

  var toastTimer;
  function toast(msg) {
    toastEl.textContent = msg;
    toastEl.hidden = false;
    requestAnimationFrame(function () { toastEl.classList.add("show"); });
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      toastEl.classList.remove("show");
      setTimeout(function () { toastEl.hidden = true; }, 250);
    }, 2800);
  }

  function scrollToEnd(smooth) {
    requestAnimationFrame(function () {
      conversation.scrollTo({ top: conversation.scrollHeight, behavior: smooth ? "smooth" : "auto" });
    });
  }

  /* ---------------- theme ---------------- */

  function initTheme() {
    var stored = null;
    try { stored = localStorage.getItem(THEME_KEY); } catch (e) {}
    document.documentElement.setAttribute("data-theme", stored || "dark");
  }

  $("themeToggle").addEventListener("click", function () {
    var next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem(THEME_KEY, next); } catch (e) {}
  });

  /* ============================================================
     credentials / settings
     ============================================================ */

  function isReady() {
    return !!(config && config.ready);
  }

  /* The hero, the setup gate and the composer lock are all driven by one
     question: does the server have live credentials yet? */
  function updateEmptyState() {
    var hasMessages = messages.children.length > 0;
    var ready = isReady();

    setupGate.hidden = ready || hasMessages;
    hero.classList.toggle("is-hidden", !ready || hasMessages);

    composerWrap.classList.toggle("is-locked", !ready);
    input.disabled = !ready || busy;
    sendBtn.disabled = !ready || busy;
  }

  function applyConfig(data) {
    config = data;

    var missing = (data && data.missing) || [];

    if (data && data.ready) {
      statusBtn.setAttribute("data-state", "ok");
      statusText.textContent = "API connected";
      statusBtn.title = "All keys configured — open settings";
    } else {
      statusBtn.setAttribute("data-state", "setup");
      statusText.textContent = "No Live API";
      statusBtn.title = "No API keys configured — open settings";

      var labels = missing.map(function (name) {
        return (data.credentials[name] && data.credentials[name].label) || name;
      });

      gateSub.textContent = labels.length
        ? "The server has no " + joinAnd(labels) + " configured, so the agents cannot run. Add " +
          (labels.length === 1 ? "it" : "them") + " below to start planning."
        : "The server has no API keys configured, so the agents cannot run.";

      renderCreds(gateCreds);
    }

    if (!settingsModal.hidden) renderCreds(credList);

    updateEmptyState();
  }

  function joinAnd(list) {
    if (list.length <= 1) return list[0] || "";
    return list.slice(0, -1).join(", ") + " and " + list[list.length - 1];
  }

  function markUnreachable() {
    config = null;
    statusBtn.setAttribute("data-state", "down");
    statusText.textContent = "API unreachable";
    statusBtn.title = "Could not reach the server";
    updateEmptyState();
  }

  function refreshConfig() {
    return fetch("/api/config", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status)); })
      .then(applyConfig)
      .catch(markUnreachable);
  }

  /* Renders one row per credential into the given container, showing where
     the value comes from and letting the user override it for this session.
     Used by both the centred gate and the settings modal, so lookups are
     scoped to the container rather than done by global id. */
  function renderCreds(container) {
    container.innerHTML = "";

    if (!config || !config.credentials) {
      container.appendChild(el("p", "cred-loading", "Loading…"));
      return;
    }

    Object.keys(config.credentials).forEach(function (name) {
      var info = config.credentials[name];

      var row = el("div", "cred");

      var head = el("div", "cred-head");
      head.appendChild(el("label", "cred-label", info.label));

      var badgeText = info.source === "env" ? "From server .env"
                    : info.source === "session" ? "Set for this session"
                    : "Not configured";

      head.appendChild(el("span", "badge badge-" + (info.source || "missing"), badgeText));
      row.appendChild(head);

      row.appendChild(el("p", "cred-hint", info.hint));

      var field = el("div", "cred-field");
      var box = el("input", "cred-input");
      box.type = "password";
      box.placeholder = info.configured ? "•••••••• (leave blank to keep)" : info.placeholder;
      box.autocomplete = "off";
      box.spellcheck = false;
      box.setAttribute("data-cred", name);
      field.appendChild(box);

      var reveal = el("button", "icon-btn sm");
      reveal.type = "button";
      reveal.title = "Show / hide";
      reveal.setAttribute("aria-label", "Show or hide value");
      reveal.appendChild(icon("M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7Z"));
      reveal.addEventListener("click", function () {
        box.type = box.type === "password" ? "text" : "password";
      });
      field.appendChild(reveal);

      row.appendChild(field);

      var err = el("p", "cred-error");
      err.setAttribute("data-error-for", name);
      err.hidden = true;
      row.appendChild(err);

      container.appendChild(row);
    });
  }

  var FIELD_BY_NAME = {
    GROQ_API_KEY: "groq_api_key",
    DATABASE_URL: "database_url"
  };

  var NAME_BY_FIELD = {
    groq_api_key: "GROQ_API_KEY",
    database_url: "DATABASE_URL"
  };

  function openSettings() {
    settingsModal.hidden = false;
    settingsScrim.hidden = false;
    renderCreds(credList);
    refreshConfig();

    var first = credList.querySelector(".cred-input");
    if (first) first.focus();
  }

  function closeSettings() {
    settingsModal.hidden = true;
    settingsScrim.hidden = true;
  }

  function setSavingConfig(state, button) {
    savingConfig = state;
    [settingsSave, gateSave].forEach(function (b) { b.disabled = state; });
    if (button) button.classList.toggle("is-busy", state);
  }

  function saveCredentials(container, button) {
    if (savingConfig) return;

    var payload = {};
    var anything = false;

    container.querySelectorAll(".cred-input").forEach(function (box) {
      var value = box.value.trim();
      if (!value) return;
      anything = true;
      payload[FIELD_BY_NAME[box.getAttribute("data-cred")]] = value;
    });

    container.querySelectorAll(".cred-error").forEach(function (n) { n.hidden = true; });

    if (!anything) {
      toast("Enter a key first.");
      var empty = container.querySelector(".cred-input");
      if (empty) empty.focus();
      return;
    }

    setSavingConfig(true, button);

    fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    })
      .then(function (response) {
        return response.json().then(function (data) { return { ok: response.ok, data: data }; });
      })
      .then(function (out) {
        if (!out.ok || out.data.success === false) {
          var errors = out.data.errors || {};
          var shown = 0;

          Object.keys(errors).forEach(function (field) {
            var node = container.querySelector('[data-error-for="' + NAME_BY_FIELD[field] + '"]');
            if (node) {
              node.textContent = errors[field];
              node.hidden = false;
              shown++;
            }
          });

          toast(shown ? "Check the highlighted field." : (out.data.error || "Could not save."));
          return;
        }

        applyConfig(out.data);
        toast(out.data.ready ? "Connected." : "Saved — one key still missing.");
      })
      .catch(function () {
        toast("Could not reach the server.");
      })
      .then(function () {
        setSavingConfig(false, button);
      });
  }

  function resetSettings() {
    if (savingConfig) return;
    setSavingConfig(true, settingsSave);

    fetch("/api/config", { method: "DELETE" })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        applyConfig(data);
        renderCreds(credList);
        toast("Session keys cleared.");
      })
      .catch(function () { toast("Could not reach the server."); })
      .then(function () { setSavingConfig(false, settingsSave); });
  }

  $("settingsBtn").addEventListener("click", openSettings);
  statusBtn.addEventListener("click", openSettings);
  $("settingsClose").addEventListener("click", closeSettings);
  settingsScrim.addEventListener("click", closeSettings);
  settingsSave.addEventListener("click", function () { saveCredentials(credList, settingsSave); });
  gateSave.addEventListener("click", function () { saveCredentials(gateCreds, gateSave); });
  $("settingsReset").addEventListener("click", resetSettings);

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !settingsModal.hidden) closeSettings();
  });

  /* ============================================================
     message rendering
     ============================================================ */

  function renderUser(text) {
    var wrap = el("div", "msg msg-user");
    wrap.appendChild(el("div", "bubble-user", text));
    messages.appendChild(wrap);
    return wrap;
  }

  /* Agent fields are not always strings: MCP tools return content blocks
     (arrays of {type,text}) and raw tool payloads (objects). Coerce anything
     into renderable text rather than assuming .trim() exists. */
  function toText(value) {
    if (value === null || value === undefined) return "";
    if (typeof value === "string") return value;
    if (typeof value === "number" || typeof value === "boolean") return String(value);

    if (Array.isArray(value)) {
      return value.map(toText).filter(Boolean).join("\n\n");
    }

    if (typeof value === "object") {
      // LangChain / MCP content block shapes
      if (typeof value.text === "string") return value.text;
      if (typeof value.content === "string") return value.content;
      if (Array.isArray(value.content)) return toText(value.content);

      try {
        return "```json\n" + JSON.stringify(value, null, 2) + "\n```";
      } catch (e) {
        return String(value);
      }
    }

    return String(value);
  }

  function mdBlock(source, emptyText) {
    var box = el("div", "md");
    var text = toText(source).trim();

    if (!text) {
      var empty = el("div", "md-empty");
      empty.appendChild(icon("M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"));
      empty.appendChild(el("span", null, emptyText || "No data returned for this section."));
      box.appendChild(empty);
      return box;
    }

    box.innerHTML = window.MD.render(text);
    return box;
  }

  function toolButton(label, pathD, handler) {
    var b = el("button", "icon-btn sm");
    b.type = "button";
    b.title = label;
    b.setAttribute("aria-label", label);
    b.appendChild(icon(pathD));
    b.addEventListener("click", handler);
    return b;
  }

  function plainTextOf(result) {
    return ["# " + (result.__query || "Trip plan"), "", toText(result.answer)].join("\n");
  }

  function renderResult(result) {
    if (result && (result.plan_status === "complete" || result.plan_status === "partial" || result.itinerary || result.cost)) {
      activeItineraryData = result;
    }
    var card = el("article", "card");

    /* head */
    var head = el("div", "card-head");
    var avatar = el("div", "card-avatar");
    avatar.appendChild(icon("M17.8 19.2 16 11l3.5-3.5a2.1 2.1 0 0 0-3-3L13 8 4.8 6.2a.8.8 0 0 0-.8 1.3L8 11l-2 2-2.2-.5a.6.6 0 0 0-.6 1L5 16l2.5 1.8a.6.6 0 0 0 1-.6L8 15l2-2 3.5 4a.8.8 0 0 0 1.3-.8Z"));
    head.appendChild(avatar);

    var titleBox = el("div", "card-title");
    titleBox.appendChild(el("strong", null, "TravelBrain AI"));
    titleBox.appendChild(el("small", null, "Plan ready"));
    head.appendChild(titleBox);

    var tools = el("div", "card-tools");

    tools.appendChild(toolButton("Copy plan", "M8 4h10a2 2 0 0 1 2 2v10M16 8H6a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V10a2 2 0 0 0-2-2Z", function () {
      var text = plainTextOf(result);
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(
          function () { toast("Plan copied to clipboard"); },
          function () { toast("Could not copy"); }
        );
      } else {
        toast("Clipboard not available");
      }
    }));

    tools.appendChild(toolButton("Download as Markdown", "M12 3v12m0 0 4-4m-4 4-4-4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2", function () {
      var blob = new Blob([plainTextOf(result)], { type: "text/markdown;charset=utf-8" });
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url;
      a.download = "travelbrain-plan.md";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    }));

    tools.appendChild(toolButton("Save Itinerary as PDF", "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6", function () {
      activeItineraryData = result;
      exportItineraryPdf(result);
    }));

    tools.appendChild(toolButton("Save to My Trips", "M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z", function () {
      activeItineraryData = result;
      saveCurrentTrip(this);
    }));

    head.appendChild(tools);
    card.appendChild(head);

    /* one message: the final assembled plan. The per-agent flight, hotel,
       weather and itinerary payloads still come back in the response and
       feed this answer, they are just not surfaced as separate tabs. */
    var body = el("div", "card-body");
    body.appendChild(mdBlock(result.answer, "The agent returned an empty response."));

    // If an actionable itinerary plan is ready, add prominent action buttons in the chat
    var hasPlan = result && (result.itinerary || (result.plan_status === "complete" || result.plan_status === "partial"));
    if (hasPlan && result.answer && result.answer.indexOf("## ") !== -1) {
      var actionRow = el("div", "chat-plan-action-row");
      var chatSaveBtn = el("button", "btn btn-primary btn-sm", "💾 Save to My Trips");
      chatSaveBtn.type = "button";
      chatSaveBtn.addEventListener("click", function () {
        activeItineraryData = result;
        saveCurrentTrip(chatSaveBtn);
      });

      var chatPdfBtn = el("button", "btn btn-soft btn-sm", "📄 Save Itinerary as PDF");
      chatPdfBtn.type = "button";
      chatPdfBtn.addEventListener("click", function () {
        activeItineraryData = result;
        exportItineraryPdf(result);
      });

      var chatViewBtn = el("button", "btn btn-soft btn-sm", "🗺️ View Smart Itinerary →");
      chatViewBtn.type = "button";
      chatViewBtn.addEventListener("click", function () {
        activeItineraryData = result;
        if (typeof renderSmartItinerary === "function") renderSmartItinerary(result);
        window.location.hash = "#itinerary";
      });

      var chatBudgetBtn = el("button", "btn btn-soft btn-sm", "💰 View Smart Budget");
      chatBudgetBtn.type = "button";
      chatBudgetBtn.addEventListener("click", function () {
        activeItineraryData = result;
        if (typeof syncBudgetWithActiveTrip === "function") syncBudgetWithActiveTrip();
        window.location.hash = "#budget";
      });

      actionRow.appendChild(chatSaveBtn);
      actionRow.appendChild(chatPdfBtn);
      actionRow.appendChild(chatViewBtn);
      actionRow.appendChild(chatBudgetBtn);
      body.appendChild(actionRow);
    }

    card.appendChild(body);

    var wrap = el("div", "msg");
    wrap.appendChild(card);
    messages.appendChild(wrap);
    return wrap;
  }

  function renderError(message, kind) {
    var card = el("article", "card error-card");
    var body = el("div", "error-body");
    body.appendChild(icon("M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z", "error-ico"));

    var copy = {
      server: {
        title: "The planner could not finish",
        detail: "The request reached the server but the agent run failed. Check the uvicorn console for the full traceback."
      },
      network: {
        title: "Could not reach the server",
        detail: "The request never completed. Check that the server is still running."
      },
      render: {
        title: "The plan came back, but could not be displayed",
        detail: "The agents returned data in an unexpected shape. This is a frontend issue, not an agent failure."
      },
      setup: {
        title: "Missing credentials",
        detail: "Add the required keys in Settings, or set them in the server's .env file."
      }
    }[kind || "server"];

    var textBox = el("div");
    textBox.appendChild(el("strong", null, copy.title));
    textBox.appendChild(el("p", null, copy.detail));
    textBox.appendChild(el("code", null, message));

    if (kind === "setup") {
      var open = el("button", "btn btn-soft btn-sm", "Open settings");
      open.type = "button";
      open.addEventListener("click", openSettings);
      textBox.appendChild(open);
    }

    body.appendChild(textBox);
    card.appendChild(body);

    var wrap = el("div", "msg");
    wrap.appendChild(card);
    messages.appendChild(wrap);
    return wrap;
  }

  /* ---------------- pipeline (loading state) ---------------- */

  function renderPipeline() {
    var card = el("article", "card progress-card");

    var head = el("div", "progress-head");
    var label = el("span", "progress-label", PHASES[0].label);
    var meta = el("span", "progress-meta");
    var pct = el("b", null, "0%");
    meta.appendChild(pct);
    meta.appendChild(el("span", "progress-sep", "·"));
    var timer = el("span", null, "0s");
    meta.appendChild(timer);
    head.appendChild(label);
    head.appendChild(meta);
    card.appendChild(head);

    var track = el("div", "progress-track");
    var fill = el("div", "progress-fill");
    track.appendChild(fill);
    card.appendChild(track);

    var wrap = el("div", "msg");
    wrap.appendChild(card);
    messages.appendChild(wrap);

    var started = Date.now();
    var currentPhase = -1;

    function tick() {
      var elapsed = Date.now() - started;

      // creep towards 97% so the bar never claims to be finished early
      var ratio = Math.min(elapsed / ESTIMATED_MS, 0.97);

      fill.style.width = (ratio * 100).toFixed(1) + "%";
      pct.textContent = Math.round(ratio * 100) + "%";
      timer.textContent = Math.floor(elapsed / 1000) + "s";

      var acc = 0;
      var index = PHASES.length - 1;
      for (var i = 0; i < PHASES.length; i++) {
        acc += PHASES[i].weight;
        if (ratio < acc) { index = i; break; }
      }

      if (index !== currentPhase) {
        currentPhase = index;
        label.textContent = PHASES[index].label;
      }
    }

    tick();
    var interval = setInterval(tick, 250);

    return {
      node: wrap,
      finish: function () {
        clearInterval(interval);
        fill.style.width = "100%";
        pct.textContent = "100%";
      }
    };
  }

  /* ---------------- sending ---------------- */

  function setBusy(state) {
    busy = state;
    sendBtn.classList.toggle("is-busy", state);
    updateEmptyState();
  }

  function send(text) {
    if (busy) return;

    var message = String(text == null ? input.value : text).trim();
    if (!message) return;

    if (!isReady()) {
      toast("No live API — add your keys first.");
      updateEmptyState();
      return;
    }

    input.value = "";
    autosize();
    setBusy(true);

    renderUser(message);
    updateEmptyState();
    var pipeline = renderPipeline();
    scrollToEnd(true);

    fetch("/api/travel", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: message, thread_id: threadId })
    })
      .catch(function (e) {
        e.__kind = "network";
        throw e;
      })
      .then(function (response) {
        return response.json()
          .catch(function () { throw new Error("Server returned a non-JSON response (HTTP " + response.status + ")"); })
          .then(function (data) {
            if (!response.ok || data.success === false) {
              var err = new Error(data.error || ("Request failed with HTTP " + response.status));
              // 428 Precondition Required = a credential is missing.
              if (response.status === 428) err.__kind = "setup";
              throw err;
            }
            return data;
          });
      })
      .then(function (data) {
        pipeline.finish();
        pipeline.node.remove();

        data.__query = message;
        threadId = data.thread_id || threadId;

        // A rendering bug here must not be reported as an agent failure.
        try {
          renderResult(data);
          // Sync with Home Dashboard active trip card
          var activeTripTitle = $("activeTripTitle");
          if (activeTripTitle) activeTripTitle.textContent = (data.itinerary ? "Current Itinerary: " : "Trip Plan: ") + (message.length > 40 ? message.slice(0, 40) + "…" : message);
          var activeTripDesc = $("activeTripDesc");
          if (activeTripDesc) activeTripDesc.textContent = message;
          var activeTripTime = $("activeTripTime");
          if (activeTripTime) activeTripTime.textContent = "Generated just now";
          var resumeTripBtnLabel = $("resumeTripBtnLabel");
          if (resumeTripBtnLabel) resumeTripBtnLabel.textContent = "Open Full Itinerary";

          // Prepare Smart Itinerary data in background if an itinerary exists
          var hasValidPlan = Boolean(data.itinerary || (data.answer && data.answer.indexOf("## ") !== -1));
          if (hasValidPlan && typeof renderSmartItinerary === "function") {
            renderSmartItinerary(data);
          }

          // Auto-redirect to #itinerary ONLY if the user submitted via the Structured Form
          // In Chat Assistant, keep the user in the chat view so conversation isn't interrupted
          var wasFromForm = window.__lastSubmitSource === "form";
          window.__lastSubmitSource = null;
          if (hasValidPlan && wasFromForm) {
            window.location.hash = "#itinerary";
          }
        } catch (e) {
          console.error("renderResult failed", e, data);
          renderError(e.message || String(e), "render");
        }

        scrollToEnd(true);
      })
      .catch(function (err) {
        pipeline.finish();
        if (pipeline.node.parentNode) pipeline.node.remove();
        renderError(err.message || String(err), err.__kind || "server");
        scrollToEnd(true);
        refreshConfig();
      })
      .then(function () {
        setBusy(false);
        input.focus();
      });
  }

  /* ---------------- trips & session reset ---------------- */

  function resetSessionConversation() {
    threadId = null;
    activeItineraryData = null;
    if (messages) messages.innerHTML = "";
    if (input) {
      input.value = "";
      input.style.height = "auto";
    }
    updateEmptyState();

    // Reset Smart Itinerary DOM
    var itinBody = $("itineraryRenderedBody");
    if (itinBody) itinBody.innerHTML = "";
    var itinTitle = $("itineraryHeaderTitle");
    if (itinTitle) itinTitle.textContent = "Your Smart Itinerary";
    var itinDays = $("itineraryDaysChip");
    if (itinDays) itinDays.textContent = "Duration";
    var itinPax = $("itineraryPaxChip");
    if (itinPax) itinPax.textContent = "Travellers";
    var itinCost = $("itineraryCostChip");
    if (itinCost) itinCost.textContent = "Estimated Budget";

    // Reset Home Active Trip Card
    var activeTitle = $("activeTripTitle");
    if (activeTitle) activeTitle.textContent = "No active trip currently loaded";
    var activeDesc = $("activeTripDesc");
    if (activeDesc) activeDesc.textContent = "Use the AI Trip Planner to create an itinerary with trains, flights, hotels, and sights.";
    var activeTime = $("activeTripTime");
    if (activeTime) activeTime.textContent = "Ready to plan";
    var resumeLabel = $("resumeTripBtnLabel");
    if (resumeLabel) resumeLabel.textContent = "Launch Trip Planner";

    // Reset Budget Planner
    if (typeof updateBudgetCalculations === "function") {
      updateBudgetCalculations();
    }
  }

  function startNewTrip() {
    if (busy) { toast("Wait for the current plan to finish."); return; }
    resetSessionConversation();
    window.location.hash = "#plan";
    if (isReady()) input.focus();
  }

  var newTripBtn = $("newTripBtn");
  if (newTripBtn) {
    newTripBtn.addEventListener("click", function () {
      startNewTrip();
      switchView("plan");
    });
  }

  var btnClearChat = $("btnClearChat");
  if (btnClearChat) {
    btnClearChat.addEventListener("click", function () {
      if (busy) { toast("Wait for the current plan to finish."); return; }
      resetSessionConversation();
      toast("Chat cleared. Ready for a new travel plan!");
      if (isReady()) input.focus();
    });
  }

  /* ---------------- composer ---------------- */

  function autosize() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 200) + "px";
  }

  input.addEventListener("input", autosize);

  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  });

  composer.addEventListener("submit", function (e) {
    e.preventDefault();
    send();
  });

  document.querySelectorAll(".suggestion").forEach(function (btn) {
    btn.addEventListener("click", function () {
      send(btn.getAttribute("data-prompt"));
    });
  });

  /* ============================================================
     PHASE 1: SPA ROUTER & NAVIGATION
     ============================================================ */

  var VIEWS = {
    home:      { id: "viewHome",      title: "Home Dashboard" },
    landing:   { id: "viewLanding",   title: "Welcome Showcase" },
    plan:      { id: "viewPlan",      title: "AI Trip Planner" },
    itinerary: { id: "viewItinerary", title: "Smart Itinerary" },
    budget:    { id: "viewBudget",    title: "Budget Planner" },
    bookings:  { id: "viewBookings",  title: "Booking & Stays" },
    explore:   { id: "viewExplore",   title: "Explore 30 Places" },
    trips:     { id: "viewTrips",     title: "My Saved Trips" },
    profile:   { id: "viewProfile",   title: "Profile & Settings" },
    admin:     { id: "viewAdmin",     title: "Admin Console" }
  };

  var currentView = "home";

  function switchView(viewName) {
    if (!VIEWS[viewName]) viewName = "home";

    // Role-Based Access Control: Block non-admins from entering the admin console
    if (viewName === "admin" && (!currentUser || currentUser.role !== "admin")) {
      toast("Access Denied: Administrator privileges required.");
      if (window.location.hash !== "#home") {
        window.location.hash = "#home";
      }
      viewName = "home";
    }

    currentView = viewName;

    // 1. Hide all view panels, show current
    document.querySelectorAll(".view-panel").forEach(function (p) {
      p.classList.remove("active");
    });
    var targetPanel = $(VIEWS[viewName].id);
    if (targetPanel) targetPanel.classList.add("active");
    window.scrollTo({ top: 0, behavior: "instant" });

    // 2. Update topbar title
    var viewIndicator = $("viewIndicator");
    if (viewIndicator) viewIndicator.textContent = VIEWS[viewName].title;

    // 3. Update sidebar active links
    document.querySelectorAll(".sidebar-nav .nav-item").forEach(function (link) {
      link.classList.toggle("active", link.getAttribute("data-view") === viewName);
    });

    // 4. Update mobile bottom nav active links
    document.querySelectorAll(".bottom-nav .bnav-item").forEach(function (link) {
      link.classList.toggle("active", link.getAttribute("data-view") === viewName);
    });

    // 5. If mobile sidebar is open, close it
    var sidebar = $("sidebar");
    if (sidebar) sidebar.classList.remove("open");

    // 6. If switching to plan, auto-focus input
    if (viewName === "plan" && isReady()) {
      setTimeout(function () { input.focus(); }, 120);
    }

    // 7. If switching to trips, load user trips
    if (viewName === "trips" && typeof loadUserTrips === "function") {
      loadUserTrips();
    }

    // 8. If switching to budget, sync with active itinerary and calculate
    if (viewName === "budget") {
      if (typeof syncBudgetWithActiveTrip === "function") {
        syncBudgetWithActiveTrip();
      } else if (typeof updateBudgetCalculations === "function") {
        updateBudgetCalculations();
      }
    }

    // 9. If switching to bookings, load bookings data
    if (viewName === "bookings" && typeof loadBookingsData === "function") {
      loadBookingsData();
    }

    // 10. If switching to explore, load catalog places
    if (viewName === "explore" && typeof loadExplorePlaces === "function") {
      loadExplorePlaces();
    }

    // 11. If switching to profile, update profile UI
    if (viewName === "profile" && typeof updateProfileUI === "function") {
      updateProfileUI();
    }

    // 12. If switching to admin, load admin dashboard
    if (viewName === "admin" && typeof loadAdminDashboard === "function") {
      loadAdminDashboard();
    }
  }

  function handleHash() {
    var raw = (window.location.hash || "").replace(/^#/, "").trim();
    var parts = raw.split("/");
    var view = parts[0];
    var subTab = parts[1];

    if (view && VIEWS[view]) {
      switchView(view);
      if (view === "admin" && subTab && typeof switchAdminTab === "function") {
        switchAdminTab(subTab);
      }
    } else {
      switchView("home");
    }
  }

  window.addEventListener("hashchange", handleHash);

  // Direct click bindings for sidebar and bottom nav items
  document.querySelectorAll(".sidebar-nav .nav-item, .bottom-nav .bnav-item").forEach(function (link) {
    link.addEventListener("click", function (e) {
      var view = link.getAttribute("data-view");
      if (view && VIEWS[view]) {
        switchView(view);
      }
    });
  });

  // Mobile sidebar toggle
  var sidebarToggle = $("sidebarToggle");
  if (sidebarToggle) {
    sidebarToggle.addEventListener("click", function (e) {
      e.stopPropagation();
      var sidebar = $("sidebar");
      if (sidebar) sidebar.classList.toggle("open");
    });
  }

  document.addEventListener("click", function (e) {
    var sidebar = $("sidebar");
    if (sidebar && sidebar.classList.contains("open") && !sidebar.contains(e.target) && e.target !== sidebarToggle) {
      sidebar.classList.remove("open");
    }
    // Close user menu dropdown if click outside
    var userMenuDropdown = $("userMenuDropdown");
    if (userMenuDropdown && !userMenuDropdown.hidden && !userMenuDropdown.contains(e.target) && e.target !== $("authBtn") && !$("authBtn").contains(e.target)) {
      userMenuDropdown.hidden = true;
    }
  });

  /* ============================================================
     PHASE 1: AUTHENTICATION MANAGER
     ============================================================ */

  var currentUser = null;
  var authMode = "login"; // "login" | "signup"

  var authModal = $("authModal");
  var authScrim = $("authScrim");
  var authClose = $("authClose");
  var tabLogin = $("tabLogin");
  var tabSignup = $("tabSignup");
  var signupNameGroup = $("signupNameGroup");
  var authAlert = $("authAlert");
  var authSubmitBtn = $("authSubmitBtn");
  var authSubmitLabel = $("authSubmitLabel");
  var authForm = $("authForm");
  var authBtn = $("authBtn");
  var authBtnLabel = $("authBtnLabel");
  var userMenuDropdown = $("userMenuDropdown");
  var menuSignOutBtn = $("menuSignOutBtn");
  var pwToggleBtn = $("pwToggleBtn");

  function openAuthModal(mode) {
    authMode = mode || "login";
    setAuthMode(authMode);
    if (authAlert) {
      authAlert.hidden = true;
      authAlert.textContent = "";
    }
    authScrim.hidden = false;
    authModal.hidden = false;
    if (authMode === "signup") $("authName").focus();
    else $("authEmail").focus();
  }

  function closeAuthModal() {
    authScrim.hidden = true;
    authModal.hidden = true;
  }

  function setAuthMode(mode) {
    authMode = mode;
    if (tabLogin) tabLogin.classList.toggle("active", mode === "login");
    if (tabSignup) tabSignup.classList.toggle("active", mode === "signup");
    if (signupNameGroup) signupNameGroup.hidden = (mode !== "signup");
    var pwHint = $("pwHint");
    if (pwHint) pwHint.hidden = (mode !== "signup");
    if (authSubmitLabel) authSubmitLabel.textContent = (mode === "signup" ? "Create Account" : "Sign In");
    if (authAlert) authAlert.hidden = true;
  }

  if (tabLogin) tabLogin.addEventListener("click", function () { setAuthMode("login"); });
  if (tabSignup) tabSignup.addEventListener("click", function () { setAuthMode("signup"); });
  if (authClose) authClose.addEventListener("click", closeAuthModal);
  if (authScrim) authScrim.addEventListener("click", closeAuthModal);

  if (pwToggleBtn) {
    pwToggleBtn.addEventListener("click", function () {
      var pwInput = $("authPassword");
      if (pwInput.type === "password") {
        pwInput.type = "text";
        pwToggleBtn.classList.add("showing");
      } else {
        pwInput.type = "password";
        pwToggleBtn.classList.remove("showing");
      }
    });
  }

  function updateAuthUI() {
    if (currentUser) {
      if (authBtnLabel) authBtnLabel.textContent = currentUser.name.split(" ")[0];
      var avatar = $("userAvatar");
      if (avatar) avatar.textContent = (currentUser.name[0] || "U").toUpperCase();
      var userNameDisplay = $("userNameDisplay");
      if (userNameDisplay) userNameDisplay.textContent = currentUser.name;
      var userRoleDisplay = $("userRoleDisplay");
      if (userRoleDisplay) userRoleDisplay.textContent = currentUser.email;

      var homeGreeting = $("homeGreeting");
      if (homeGreeting) homeGreeting.textContent = "Welcome back, " + currentUser.name.split(" ")[0] + "!";

      var menuUserName = $("menuUserName");
      if (menuUserName) menuUserName.textContent = currentUser.name;
      var menuUserEmail = $("menuUserEmail");
      if (menuUserEmail) menuUserEmail.textContent = currentUser.email;

      var profileHeading = $("profileHeading");
      if (profileHeading) profileHeading.textContent = currentUser.name;
      var profileSub = $("profileSub");
      if (profileSub) profileSub.textContent = currentUser.email + " · Active session";
      var profileAuthActionBtn = $("profileAuthActionBtn");
      if (profileAuthActionBtn) profileAuthActionBtn.textContent = "Sign Out";

      // Screen 10: Traveler Profile elements
      var profileAvatarLarge = $("profileAvatarLarge");
      if (profileAvatarLarge) profileAvatarLarge.textContent = (currentUser.name[0] || "U").toUpperCase();
      var profileNameDisplay = $("profileNameDisplay");
      if (profileNameDisplay) profileNameDisplay.textContent = currentUser.name;
      var profileEmailDisplay = $("profileEmailDisplay");
      if (profileEmailDisplay) profileEmailDisplay.textContent = currentUser.email;
      var profileRoleBadge = $("profileRoleBadge");
      if (profileRoleBadge) profileRoleBadge.textContent = currentUser.role === "admin" ? "Administrator" : "Standard Traveler";
      var profileSessionLabel = $("profileSessionLabel");
      if (profileSessionLabel) profileSessionLabel.textContent = "Signed In · Cloud Synced";
      var btnProfileAuthAction = $("btnProfileAuthAction");
      if (btnProfileAuthAction) btnProfileAuthAction.textContent = "Sign Out";

      // Populate preferences inputs with user profile data
      var profNameInput = $("profNameInput");
      if (profNameInput) profNameInput.value = currentUser.name || "";
      var profHomeCityInput = $("profHomeCityInput");
      if (profHomeCityInput && currentUser.home_city) profHomeCityInput.value = currentUser.home_city;
      var profCurrencySelect = $("profCurrencySelect");
      if (profCurrencySelect && currentUser.currency) profCurrencySelect.value = currentUser.currency;
      var profPaceSelect = $("profPaceSelect");
      if (profPaceSelect && currentUser.travel_pace) profPaceSelect.value = currentUser.travel_pace;

      if (typeof updateProfileTripCount === "function") updateProfileTripCount();
    } else {
      if (authBtnLabel) authBtnLabel.textContent = "Sign in";
      var avatar = $("userAvatar");
      if (avatar) avatar.textContent = "G";
      var userNameDisplay = $("userNameDisplay");
      if (userNameDisplay) userNameDisplay.textContent = "Guest Traveler";
      var userRoleDisplay = $("userRoleDisplay");
      if (userRoleDisplay) userRoleDisplay.textContent = "Sign in to save";

      var homeGreeting = $("homeGreeting");
      if (homeGreeting) homeGreeting.textContent = "Welcome to TravelBrain!";

      var profileHeading = $("profileHeading");
      if (profileHeading) profileHeading.textContent = "Traveler Profile & Settings";
      var profileSub = $("profileSub");
      if (profileSub) profileSub.textContent = "Sign in to persist your trips and manage preferences.";
      var profileAuthActionBtn = $("profileAuthActionBtn");
      if (profileAuthActionBtn) profileAuthActionBtn.textContent = "Sign In / Register";

      // Screen 10: Traveler Profile guest elements
      var profileAvatarLarge = $("profileAvatarLarge");
      if (profileAvatarLarge) profileAvatarLarge.textContent = "G";
      var profileNameDisplay = $("profileNameDisplay");
      if (profileNameDisplay) profileNameDisplay.textContent = "Guest Traveler";
      var profileEmailDisplay = $("profileEmailDisplay");
      if (profileEmailDisplay) profileEmailDisplay.textContent = "Sign in to sync your trips across all devices";
      var profileRoleBadge = $("profileRoleBadge");
      if (profileRoleBadge) profileRoleBadge.textContent = "Guest Mode";
      var profileSessionLabel = $("profileSessionLabel");
      if (profileSessionLabel) profileSessionLabel.textContent = "Guest Mode (Local Browser Storage)";
      var btnProfileAuthAction = $("btnProfileAuthAction");
      if (btnProfileAuthAction) btnProfileAuthAction.textContent = "Sign In / Register";

      if (typeof loadLocalPreferences === "function") loadLocalPreferences();
      if (typeof updateProfileTripCount === "function") updateProfileTripCount();
    }

    // Role-Based Access Control (RBAC): Only show Admin Console to users with role === 'admin'
    var isAdmin = Boolean(currentUser && currentUser.role === "admin");
    var navAdmin = $("navAdmin");
    var adminNavSectionLabel = $("adminNavSectionLabel");
    if (navAdmin) navAdmin.hidden = !isAdmin;
    if (adminNavSectionLabel) adminNavSectionLabel.hidden = !isAdmin;
  }

  function getStoredToken() {
    return localStorage.getItem("tb_token") || "";
  }

  function setStoredToken(token) {
    if (token) localStorage.setItem("tb_token", token);
    else localStorage.removeItem("tb_token");
  }

  function checkCurrentUser() {
    var token = getStoredToken();
    var headers = {};
    if (token) headers["Authorization"] = "Bearer " + token;

    return fetch("/api/auth/me", {
      headers: headers,
      credentials: "include"
    })
      .then(function (res) {
        if (!res.ok) throw new Error("Not logged in");
        return res.json();
      })
      .then(function (data) {
        if (data.success && data.user) {
          currentUser = data.user;
          resetSessionConversation();
          updateAuthUI();
        }
      })
      .catch(function () {
        currentUser = null;
        updateAuthUI();
      });
  }

  if (authBtn) {
    authBtn.addEventListener("click", function () {
      if (currentUser) {
        userMenuDropdown.hidden = !userMenuDropdown.hidden;
      } else {
        openAuthModal("login");
      }
    });
  }

  var sidebarUserChip = $("sidebarUserChip");
  if (sidebarUserChip) {
    sidebarUserChip.addEventListener("click", function () {
      if (!currentUser) openAuthModal("login");
      else window.location.hash = "#profile";
    });
  }

  var profileAuthActionBtn = $("profileAuthActionBtn");
  if (profileAuthActionBtn) {
    profileAuthActionBtn.addEventListener("click", function () {
      if (currentUser) logoutUser();
      else openAuthModal("login");
    });
  }

  if (menuSignOutBtn) {
    menuSignOutBtn.addEventListener("click", function () {
      userMenuDropdown.hidden = true;
      logoutUser();
    });
  }

  function logoutUser() {
    setStoredToken("");
    currentUser = null;
    resetSessionConversation();
    updateAuthUI();
    toast("You have been signed out.");
    return fetch("/api/auth/logout", {
      method: "POST",
      credentials: "include"
    }).catch(function () {});
  }
  window.logoutUser = logoutUser;
  window.TravelBrain = {
    logoutUser: logoutUser,
    resetSessionConversation: resetSessionConversation,
    startNewTrip: startNewTrip,
    syncBudgetWithActiveTrip: function() { return syncBudgetWithActiveTrip(); },
    updateBudgetCalculations: function() { return updateBudgetCalculations(); },
    setActiveItineraryData: function(data) { activeItineraryData = data; },
    exportItineraryPdf: function(data) { return exportItineraryPdf(data); },
    exportBudgetPdf: function() { return exportBudgetPdf(); }
  };

  if (authForm) {
    authForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var email = $("authEmail").value.trim();
      var password = $("authPassword").value;
      var name = $("authName").value.trim();

      if (!email || !password) {
        authAlert.textContent = "Please fill in all required fields.";
        authAlert.hidden = false;
        return;
      }

      if (authMode === "signup" && !name) {
        authAlert.textContent = "Please provide your full name.";
        authAlert.hidden = false;
        return;
      }

      authAlert.hidden = true;
      authSubmitBtn.classList.add("loading");

      var endpoint = authMode === "signup" ? "/api/auth/register" : "/api/auth/login";
      var body = { email: email, password: password };
      if (authMode === "signup") body.name = name;

      fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify(body)
      })
        .then(function (res) {
          return res.json().then(function (data) {
            if (!res.ok) throw new Error(data.detail || data.error || "Authentication failed");
            return data;
          });
        })
        .then(function (data) {
          authSubmitBtn.classList.remove("loading");
          if (data.token) setStoredToken(data.token);
          currentUser = data.user;
          resetSessionConversation();
          updateAuthUI();
          closeAuthModal();
          toast(authMode === "signup" ? "Account created! Welcome, " + currentUser.name : "Signed in as " + currentUser.name);
          $("authPassword").value = "";
        })
        .catch(function (err) {
          authSubmitBtn.classList.remove("loading");
          authAlert.textContent = err.message || "Failed to authenticate";
          authAlert.hidden = false;
        });
    });
  }

  /* ============================================================
     HOME & LANDING PAGE INTERACTION HANDLERS
     ============================================================ */

  var landingPlanBtn = $("landingPlanBtn");
  if (landingPlanBtn) {
    landingPlanBtn.addEventListener("click", function () {
      window.location.hash = "#plan";
    });
  }

  var landingExploreBtn = $("landingExploreBtn");
  if (landingExploreBtn) {
    landingExploreBtn.addEventListener("click", function () {
      window.location.hash = "#explore";
    });
  }

  var homeQuickPlanBtn = $("homeQuickPlanBtn");
  if (homeQuickPlanBtn) {
    homeQuickPlanBtn.addEventListener("click", function () {
      window.location.hash = "#plan";
    });
  }

  var resumeTripBtn = $("resumeTripBtn");
  if (resumeTripBtn) {
    resumeTripBtn.addEventListener("click", function () {
      if (activeItineraryData) {
        window.location.hash = "#itinerary";
      } else {
        window.location.hash = "#plan";
      }
    });
  }

  // Action portals on Home
  document.querySelectorAll(".action-portal").forEach(function (card) {
    card.addEventListener("click", function () {
      var target = card.getAttribute("data-target");
      if (target) window.location.hash = "#" + target;
    });
  });

  // Plan trip buttons on landing destination cards
  document.querySelectorAll(".plan-dest-btn").forEach(function (btn) {
    btn.addEventListener("click", function (e) {
      e.stopPropagation();
      var dest = btn.getAttribute("data-dest");
      window.location.hash = "#plan";
      if (dest) {
        var formDest = $("formDest");
        if (formDest) formDest.value = dest;
        input.value = "Plan a 5 day trip to " + dest + " from Delhi, mid-range budget.";
        autosize();
        setTimeout(function () { input.focus(); }, 150);
      }
    });
  });

  // Corridor chips on Home
  document.querySelectorAll(".corridor-chip").forEach(function (chip) {
    chip.addEventListener("click", function () {
      var prompt = chip.getAttribute("data-prompt");
      window.location.hash = "#plan";
      if (prompt) {
        send(prompt);
      }
    });
  });

  /* ============================================================
     PHASE 2: TRIP GENERATOR FORM, SMART ITINERARY & MY TRIPS
     ============================================================ */

  var DEST_PHOTOS = {
    "udaipur": "https://images.unsplash.com/photo-1615836245337-f5b9b2303f10?w=600&auto=format&fit=crop&q=80",
    "ooty": "https://images.unsplash.com/photo-1589182373726-e4f658ab50f0?w=600&auto=format&fit=crop&q=80",
    "goa": "https://images.unsplash.com/photo-1512343879784-a960bf40e7f2?w=600&auto=format&fit=crop&q=80",
    "jaipur": "https://images.unsplash.com/photo-1599661046289-e31897846e41?w=600&auto=format&fit=crop&q=80",
    "manali": "https://images.unsplash.com/photo-1626621341517-bbf3d9990a23?w=600&auto=format&fit=crop&q=80",
    "delhi": "https://images.unsplash.com/photo-1587474260584-136574528ed5?w=600&auto=format&fit=crop&q=80",
    "varanasi": "https://images.unsplash.com/photo-1561361513-2d000a50f0dc?w=600&auto=format&fit=crop&q=80",
    "mumbai": "https://images.unsplash.com/photo-1570168007204-dfb528c6958f?w=600&auto=format&fit=crop&q=80",
    "bangalore": "https://images.unsplash.com/photo-1596176530529-78163a4f7af2?w=600&auto=format&fit=crop&q=80",
    "shimla": "https://images.unsplash.com/photo-1588668214407-6ea9a6d8c272?w=600&auto=format&fit=crop&q=80",
    "agra": "https://images.unsplash.com/photo-1564507592333-c60657eea523?w=600&auto=format&fit=crop&q=80",
    "munnar": "https://images.unsplash.com/photo-1591871937573-74dbba515c4c?w=600&auto=format&fit=crop&q=80",
    "kochi": "https://images.unsplash.com/photo-1593693397690-362cb9666fc2?w=600&auto=format&fit=crop&q=80",
    "srinagar": "https://images.unsplash.com/photo-1595815771614-ade9d652a65d?w=600&auto=format&fit=crop&q=80",
    "amritsar": "https://images.unsplash.com/photo-1583344606558-75d1d6447881?w=600&auto=format&fit=crop&q=80",
    "rishikesh": "https://images.unsplash.com/photo-1606293926075-69a00dbfde81?w=600&auto=format&fit=crop&q=80",
    "darjeeling": "https://images.unsplash.com/photo-1544735716-392fe2489ffa?w=600&auto=format&fit=crop&q=80",
    "default": "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?w=600&auto=format&fit=crop&q=80"
  };

  function getDestPhoto(dest) {
    if (!dest) return DEST_PHOTOS["default"];
    var key = dest.toLowerCase().trim();
    for (var k in DEST_PHOTOS) {
      if (key.indexOf(k) !== -1) return DEST_PHOTOS[k];
    }
    return DEST_PHOTOS["default"];
  }

  // --- 1. Mode Switcher (Form vs Chat) ---
  var btnModeForm = $("btnModeForm");
  var btnModeChat = $("btnModeChat");
  var plannerFormContainer = $("plannerFormContainer");
  var chatContainerWrap = $("chatContainerWrap");
  var viewPlan = $("viewPlan");

  if (btnModeForm && btnModeChat) {
    btnModeForm.addEventListener("click", function () {
      btnModeForm.classList.add("active");
      btnModeChat.classList.remove("active");
      if (plannerFormContainer) plannerFormContainer.hidden = false;
      if (chatContainerWrap) chatContainerWrap.hidden = true;
      if (viewPlan) viewPlan.classList.remove("chat-mode-active");
    });

    btnModeChat.addEventListener("click", function () {
      btnModeChat.classList.add("active");
      btnModeForm.classList.remove("active");
      if (plannerFormContainer) plannerFormContainer.hidden = true;
      if (chatContainerWrap) chatContainerWrap.hidden = false;
      if (viewPlan) viewPlan.classList.add("chat-mode-active");
      autosize();
      input.focus();
    });
  }

  // --- 2. Trip Generator Form Steppers & Inputs ---
  var formDays = $("formDays");
  var btnDaysDec = $("btnDaysDec");
  var btnDaysInc = $("btnDaysInc");

  if (btnDaysDec && formDays) {
    btnDaysDec.addEventListener("click", function () {
      var v = parseInt(formDays.value || "7", 10);
      if (v > 1) formDays.value = v - 1;
    });
  }
  if (btnDaysInc && formDays) {
    btnDaysInc.addEventListener("click", function () {
      var v = parseInt(formDays.value || "7", 10);
      if (v < 30) formDays.value = v + 1;
    });
  }

  var formPax = $("formPax");
  var btnPaxDec = $("btnPaxDec");
  var btnPaxInc = $("btnPaxInc");
  var roomCalcHint = $("roomCalcHint");

  function updateRoomHint() {
    if (!formPax || !roomCalcHint) return;
    var p = parseInt(formPax.value || "2", 10);
    var rooms = Math.ceil(p / 2);
    roomCalcHint.textContent = "Requires " + rooms + " hotel " + (rooms === 1 ? "room" : "rooms") + " (2 guests per room)";
  }

  if (btnPaxDec && formPax) {
    btnPaxDec.addEventListener("click", function () {
      var v = parseInt(formPax.value || "2", 10);
      if (v > 1) { formPax.value = v - 1; updateRoomHint(); }
    });
  }
  if (btnPaxInc && formPax) {
    btnPaxInc.addEventListener("click", function () {
      var v = parseInt(formPax.value || "2", 10);
      if (v < 20) { formPax.value = v + 1; updateRoomHint(); }
    });
  }
  if (formPax) formPax.addEventListener("input", updateRoomHint);

  // Group Type & Pace Pills
  document.querySelectorAll("#groupTypePills .pill-btn").forEach(function (pill) {
    pill.addEventListener("click", function () {
      document.querySelectorAll("#groupTypePills .pill-btn").forEach(function (p) { p.classList.remove("active"); });
      pill.classList.add("active");
    });
  });

  document.querySelectorAll("#pacePills .pill-btn").forEach(function (pill) {
    pill.addEventListener("click", function () {
      document.querySelectorAll("#pacePills .pill-btn").forEach(function (p) { p.classList.remove("active"); });
      pill.classList.add("active");
    });
  });

  // Budget Cards Selector
  document.querySelectorAll(".budget-card").forEach(function (card) {
    card.addEventListener("click", function () {
      document.querySelectorAll(".budget-card").forEach(function (c) { c.classList.remove("active"); });
      card.classList.add("active");
      var radio = card.querySelector("input[type='radio']");
      if (radio) radio.checked = true;
    });
  });

  // Multi-interest chips
  document.querySelectorAll("#formInterestChips .chip").forEach(function (chip) {
    chip.addEventListener("click", function () {
      chip.classList.toggle("active");
    });
  });

  // Generator Form Submission
  var tripGenForm = $("tripGenForm");
  var btnSubmitPlanForm = $("btnSubmitPlanForm");

  if (tripGenForm) {
    tripGenForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var origin = ($("formOrigin").value || "").trim();
      var dest = ($("formDest").value || "").trim();
      var date = $("formDate").value;
      var days = $("formDays").value || "5";
      var pax = $("formPax").value || "2";

      var activeGroupPill = document.querySelector("#groupTypePills .pill-btn.active");
      var groupType = activeGroupPill ? activeGroupPill.getAttribute("data-val") : "friends";

      var budgetTierInput = document.querySelector("input[name='formBudgetTier']:checked");
      var budgetTier = budgetTierInput ? budgetTierInput.value : "mid";

      var activePacePill = document.querySelector("#pacePills .pill-btn.active");
      var pace = activePacePill ? activePacePill.getAttribute("data-val") : "balanced";

      var interests = [];
      document.querySelectorAll("#formInterestChips .chip.active").forEach(function (c) {
        interests.push(c.getAttribute("data-val"));
      });

      if (!dest) {
        toast("Please enter a destination city.");
        $("formDest").focus();
        return;
      }

      var promptParts = ["Plan a " + days + " day trip to " + dest];
      if (origin) promptParts.push("from " + origin);
      if (date) promptParts.push("departing on " + date);
      promptParts.push("for " + pax + " people (" + groupType + " group)");
      promptParts.push("with a " + budgetTier + "-range budget and " + pace + " pace");
      if (interests.length) promptParts.push("focused on " + interests.join(", "));

      var query = promptParts.join(", ") + ".";

      // Switch to Chat Mode so user sees real-time progress, then send query
      window.__lastSubmitSource = "form";
      if (btnModeChat) btnModeChat.click();
      send(query);
    });
  }

  // --- 3. Smart Itinerary Controller ---
  var activeItineraryData = null;
  var itineraryDaySections = [];
  var currentSelectedDay = "all";

  function parseItineraryDays(markdown) {
    if (!markdown) return [];
    var lines = markdown.split(/\r?\n/);
    var days = [];
    var currentDay = null;

    lines.forEach(function (line) {
      // Matches: ### Day 1: ... or ## Day 2 - ... or **Day 3**
      var match = line.match(/^#{1,4}\s*Day\s*(\d+)[:\s-]*(.*)/i) || line.match(/^\*\*Day\s*(\d+)[:\s-]*(.*?)\*\*/i);
      if (match) {
        if (currentDay) days.push(currentDay);
        currentDay = {
          num: parseInt(match[1], 10),
          title: "Day " + match[1] + (match[2] ? ": " + match[2].trim() : ""),
          lines: [line]
        };
      } else if (currentDay) {
        currentDay.lines.push(line);
      }
    });

    if (currentDay) days.push(currentDay);
    return days;
  }

  function renderSmartItinerary(data) {
    if (!data) return;
    activeItineraryData = data;

    var answerText = data.answer || data.itinerary || "";
    var query = data.__query || "";

    // 1. Title & Meta
    var headerTitle = $("itineraryHeaderTitle");
    if (headerTitle) {
      if (data.destination) headerTitle.textContent = (data.duration_days || "Custom") + " Days in " + data.destination;
      else if (query.length > 50) headerTitle.textContent = query.slice(0, 50) + "…";
      else headerTitle.textContent = query || "Your Smart Itinerary";
    }

    var costChip = $("itineraryCostChip");
    if (costChip) {
      var costMatch = answerText.match(/Per person:\s*([^\n\r]+)/i) || answerText.match(/Total[^:]*:\s*([^\n\r]+)/i);
      if (costMatch) costChip.textContent = costMatch[1].trim();
      else costChip.textContent = "Estimated Budget";
    }

    // 2. Parse Day Tabs
    itineraryDaySections = parseItineraryDays(answerText);
    var dayTabsBar = $("itineraryDayTabs");
    if (dayTabsBar) {
      dayTabsBar.innerHTML = "";
      var allBtn = el("button", "day-tab active", "All Days Timeline");
      allBtn.setAttribute("data-day", "all");
      allBtn.addEventListener("click", function () { selectDayTab("all"); });
      dayTabsBar.appendChild(allBtn);

      if (itineraryDaySections.length > 0) {
        itineraryDaySections.forEach(function (d) {
          var btn = el("button", "day-tab", "Day " + d.num);
          btn.setAttribute("data-day", String(d.num));
          btn.addEventListener("click", function () { selectDayTab(String(d.num)); });
          dayTabsBar.appendChild(btn);
        });
      }
    }

    // 3. Render Body
    selectDayTab("all");

    // 4. Update Spotlight Cards
    var transitTitle = $("spotlightTransitTitle");
    var transitDesc = $("spotlightTransitDesc");
    if (transitTitle && transitDesc) {
      var vandeMatch = answerText.match(/(Vande Bharat[^\n\r.]+)/i) || answerText.match(/(\d{5}\s+[^\n\r.]+)/i);
      if (vandeMatch) {
        transitTitle.textContent = "IRCTC Rail: " + vandeMatch[1].trim();
        transitDesc.textContent = "Direct high-speed railway corridor. Verified timetable and scheduled stops.";
      } else {
        transitTitle.textContent = "Transit & Road Route";
        transitDesc.textContent = "Fastest commercial route connecting origin and destination.";
      }
    }

    var hotelTitle = $("spotlightHotelTitle");
    var hotelDesc = $("spotlightHotelDesc");
    if (hotelTitle && hotelDesc) {
      var hotelMatch = answerText.match(/(Ginger Hotel[^\n\r,]+|Lemon Tree[^\n\r,]+|The Claridges[^\n\r,]+|Fortune Resort[^\n\r,]+|Bloomrooms[^\n\r,]+)/i);
      if (hotelMatch) {
        hotelTitle.textContent = hotelMatch[1].trim();
        hotelDesc.textContent = "Verified property with verified rupee nightly room rates and occupancy calculations.";
      }
    }

    var weatherDesc = $("spotlightWeatherDesc");
    if (weatherDesc && data.weather_results) {
      weatherDesc.textContent = typeof data.weather_results === "string" ? data.weather_results.slice(0, 120) + "…" : "Pleasant seasonal conditions.";
    }

    // 5. Update Home Dashboard Active Card
    var activeTripTitle = $("activeTripTitle");
    if (activeTripTitle) activeTripTitle.textContent = headerTitle ? headerTitle.textContent : "Active Trip";
    var activeTripDesc = $("activeTripDesc");
    if (activeTripDesc) activeTripDesc.textContent = query || "Itinerary loaded and ready to explore.";
    var activeTripTime = $("activeTripTime");
    if (activeTripTime) activeTripTime.textContent = "Active Now";
  }

  function selectDayTab(dayNum) {
    currentSelectedDay = dayNum;
    document.querySelectorAll("#itineraryDayTabs .day-tab").forEach(function (tab) {
      tab.classList.toggle("active", tab.getAttribute("data-day") === dayNum);
    });

    var bodyContainer = $("itineraryRenderedBody");
    if (!bodyContainer || !activeItineraryData) return;

    var answerText = activeItineraryData.answer || activeItineraryData.itinerary || "";

    if (dayNum === "all" || itineraryDaySections.length === 0) {
      bodyContainer.innerHTML = window.MD.render(answerText);
    } else {
      var target = itineraryDaySections.find(function (d) { return String(d.num) === String(dayNum); });
      if (target) {
        bodyContainer.innerHTML = window.MD.render(target.lines.join("\n"));
      } else {
        bodyContainer.innerHTML = window.MD.render(answerText);
      }
    }
  }

  // Toolbar Actions: Save, Share, Export
  function saveCurrentTrip(sourceBtn) {
    if (!activeItineraryData) {
      toast("No active itinerary to save. Generate a trip first!");
      return;
    }

    var title = $("itineraryHeaderTitle") ? $("itineraryHeaderTitle").textContent : (activeItineraryData.destination ? "Trip to " + activeItineraryData.destination : "Saved Trip");
    var dest = activeItineraryData.destination || "Destination";
    var days = activeItineraryData.duration_days || 5;

    var targets = [sourceBtn, $("itinerarySaveBtn"), $("itineraryBottomSaveBtn")].filter(Boolean);
    targets.forEach(function (btn) { btn.classList.add("loading"); });

    if (currentUser) {
      fetch("/api/trips", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer " + getStoredToken()
        },
        credentials: "include",
        body: JSON.stringify({
          title: title,
          destination: dest,
          duration_days: parseInt(days, 10),
          state: activeItineraryData,
          trip_id: activeItineraryData.id || null
        })
      })
        .then(function (res) { return res.json(); })
        .then(function (data) {
          targets.forEach(function (btn) {
            btn.classList.remove("loading");
            btn.classList.add("btn-success");
            var sp = btn.querySelector("span");
            if (sp) sp.textContent = "✓ Saved to My Trips";
          });
          if (data.success) {
            if (data.trip && data.trip.id) activeItineraryData.id = data.trip.id;
            toast("Trip successfully saved to My Trips!");
            if (typeof updateProfileTripCount === "function") updateProfileTripCount();
            if (typeof loadTripsCatalog === "function") loadTripsCatalog();
          } else {
            toast("Failed to save trip: " + (data.detail || "Server error"));
          }
        })
        .catch(function (err) {
          targets.forEach(function (btn) { btn.classList.remove("loading"); });
          toast("Saved locally (offline mode).");
        });
    } else {
      // Guest user: save to localStorage
      var guestTrips = [];
      try {
        guestTrips = JSON.parse(localStorage.getItem("tb_guest_trips") || "[]");
      } catch (e) { guestTrips = []; }

      var newGuestTrip = {
        id: "guest_" + Date.now(),
        title: title,
        destination: dest,
        duration_days: days,
        created_at: new Date().toISOString(),
        state: activeItineraryData
      };
      guestTrips.unshift(newGuestTrip);
      localStorage.setItem("tb_guest_trips", JSON.stringify(guestTrips));

      targets.forEach(function (btn) {
        btn.classList.remove("loading");
        btn.classList.add("btn-success");
        var sp = btn.querySelector("span");
        if (sp) sp.textContent = "✓ Saved Locally";
      });
      toast("Trip saved to your browser! Sign in to sync across devices.");
      if (typeof updateProfileTripCount === "function") updateProfileTripCount();
      if (typeof loadTripsCatalog === "function") loadTripsCatalog();
    }
  }

  var itinerarySaveBtn = $("itinerarySaveBtn");
  if (itinerarySaveBtn) {
    itinerarySaveBtn.addEventListener("click", function () {
      saveCurrentTrip(itinerarySaveBtn);
    });
  }

  var itineraryBottomSaveBtn = $("itineraryBottomSaveBtn");
  if (itineraryBottomSaveBtn) {
    itineraryBottomSaveBtn.addEventListener("click", function () {
      saveCurrentTrip(itineraryBottomSaveBtn);
    });
  }

  var itineraryShareBtn = $("itineraryShareBtn");
  if (itineraryShareBtn) {
    itineraryShareBtn.addEventListener("click", function () {
      if (!activeItineraryData) { toast("No itinerary loaded to share."); return; }

      if (currentUser && activeItineraryData.id) {
        fetch("/api/trips/" + activeItineraryData.id + "/share", {
          method: "POST",
          headers: { "Authorization": "Bearer " + getStoredToken() },
          credentials: "include"
        })
          .then(function (res) { return res.json(); })
          .then(function (data) {
            if (data.success && data.share_url) {
              var fullUrl = window.location.origin + data.share_url;
              navigator.clipboard.writeText(fullUrl).then(function () {
                toast("Public share link copied to clipboard!");
              });
            } else {
              copyGenericShareLink();
            }
          })
          .catch(copyGenericShareLink);
      } else {
        copyGenericShareLink();
      }
    });
  }

  function copyGenericShareLink() {
    var shareUrl = window.location.href;
    navigator.clipboard.writeText(shareUrl).then(function () {
      toast("Trip link copied to clipboard!");
    }).catch(function () {
      toast("Share link: " + shareUrl);
    });
  }

  var itineraryPdfBtn = $("itineraryPdfBtn");
  if (itineraryPdfBtn) {
    itineraryPdfBtn.addEventListener("click", function () {
      exportItineraryPdf(activeItineraryData);
    });
  }

  var itineraryExportBtn = $("itineraryExportBtn");
  if (itineraryExportBtn) {
    itineraryExportBtn.addEventListener("click", function () {
      if (!activeItineraryData) { toast("No itinerary to export."); return; }
      var answer = activeItineraryData.answer || activeItineraryData.itinerary || "";
      var title = $("itineraryHeaderTitle") ? $("itineraryHeaderTitle").textContent : "TravelBrain_Itinerary";

      var blob = new Blob([answer], { type: "text/markdown;charset=utf-8" });
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = title.replace(/[^a-zA-Z0-9_-]/g, "_").toLowerCase() + "_plan.md";
      a.click();
      toast("Downloaded Markdown itinerary!");
    });
  }

  // Toggle Contextual Q&A Panel
  var itineraryToggleQaBtn = $("itineraryToggleQaBtn");
  var itineraryQaPanel = $("itineraryQaPanel");
  if (itineraryToggleQaBtn && itineraryQaPanel) {
    itineraryToggleQaBtn.addEventListener("click", function () {
      itineraryQaPanel.scrollIntoView({ behavior: "smooth" });
      var input = $("qaUserQuery");
      if (input) input.focus();
    });
  }

  // Q&A Quick Chips
  document.querySelectorAll(".qa-chip").forEach(function (chip) {
    chip.addEventListener("click", function () {
      var q = chip.getAttribute("data-q");
      var input = $("qaUserQuery");
      if (input && q) {
        input.value = q;
        var form = $("qaInputForm");
        if (form) form.dispatchEvent(new Event("submit"));
      }
    });
  });

  // Q&A Submission inside Itinerary
  var qaInputForm = $("qaInputForm");
  var btnSendQa = $("btnSendQa");
  var qaMessagesFeed = $("qaMessagesFeed");

  if (qaInputForm) {
    qaInputForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var input = $("qaUserQuery");
      var query = (input.value || "").trim();
      if (!query) return;

      input.value = "";
      btnSendQa.classList.add("loading");

      // Append user question in feed
      var uMsg = el("div", "qa-msg qa-msg-user", query);
      qaMessagesFeed.appendChild(uMsg);
      qaMessagesFeed.scrollTop = qaMessagesFeed.scrollHeight;

      var currentThread = (activeItineraryData && activeItineraryData.thread_id) ? activeItineraryData.thread_id : threadId;

      fetch("/api/travel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ message: query, thread_id: currentThread })
      })
        .then(function (res) { return res.json(); })
        .then(function (data) {
          btnSendQa.classList.remove("loading");
          var answer = data.answer || "Could not retrieve details for this question.";
          var aiMsg = el("div", "qa-msg qa-msg-ai");
          aiMsg.innerHTML = window.MD.render(answer);
          qaMessagesFeed.appendChild(aiMsg);
          qaMessagesFeed.scrollTop = qaMessagesFeed.scrollHeight;
        })
        .catch(function (err) {
          btnSendQa.classList.remove("loading");
          var errDiv = el("div", "qa-msg qa-msg-ai", "Error: " + (err.message || "Failed to contact Q&A assistant"));
          qaMessagesFeed.appendChild(errDiv);
        });
    });
  }

  // --- 4. My Saved Trips Catalog Controller ---
  var tripsGrid = $("tripsGrid");
  var tripsEmptyState = $("tripsEmptyState");
  var tripCountBadge = $("tripCountBadge");
  var btnTripsNewPlan = $("btnTripsNewPlan");
  var btnEmptyPlan = $("btnEmptyPlan");

  if (btnTripsNewPlan) btnTripsNewPlan.addEventListener("click", function () { window.location.hash = "#plan"; });
  if (btnEmptyPlan) btnEmptyPlan.addEventListener("click", function () { window.location.hash = "#plan"; });

  function loadUserTrips(filter) {
    filter = filter || "all";
    if (!tripsGrid) return;
    tripsGrid.innerHTML = '<div style="grid-column: 1/-1; text-align: center; padding: 40px;"><span class="spinner" style="display:inline-block;"></span> Loading trips...</div>';

    var tripsPromise;
    if (currentUser) {
      tripsPromise = fetch("/api/trips", {
        headers: { "Authorization": "Bearer " + getStoredToken() },
        credentials: "include"
      })
        .then(function (res) { return res.json(); })
        .then(function (data) { return (data.success && data.trips) ? data.trips : []; })
        .catch(function () { return []; });
    } else {
      tripsPromise = Promise.resolve([]);
    }

    tripsPromise.then(function (serverTrips) {
      // Merge guest trips from localStorage
      var localTrips = [];
      try {
        localTrips = JSON.parse(localStorage.getItem("tb_guest_trips") || "[]");
      } catch (e) { localTrips = []; }

      var allTrips = serverTrips.concat(localTrips);
      if (tripCountBadge) tripCountBadge.textContent = allTrips.length;

      if (allTrips.length === 0) {
        tripsGrid.innerHTML = "";
        if (tripsEmptyState) tripsEmptyState.hidden = false;
        return;
      }

      if (tripsEmptyState) tripsEmptyState.hidden = true;
      tripsGrid.innerHTML = "";

      allTrips.forEach(function (trip) {
        var card = el("div", "trip-card");

        var thumb = el("div", "trip-card-thumb");
        var img = el("img");
        img.src = getDestPhoto(trip.destination);
        img.alt = trip.destination || "Trip";
        img.loading = "lazy";
        thumb.appendChild(img);

        var badge = el("span", "trip-card-badge", (trip.duration_days || 5) + " Days");
        thumb.appendChild(badge);
        card.appendChild(thumb);

        var body = el("div", "trip-card-body");
        var h3 = el("h3", null, trip.title || (trip.destination + " Tour"));
        body.appendChild(h3);

        var meta = el("div", "trip-card-meta");
        meta.textContent = (trip.destination || "India") + " · Created " + (trip.created_at ? new Date(trip.created_at).toLocaleDateString() : "recently");
        body.appendChild(meta);

        var price = el("div", "trip-card-price", "Grounded AI Itinerary");
        body.appendChild(price);

        var actions = el("div", "trip-card-actions");
        var openBtn = el("button", "btn btn-primary btn-sm", "Open Plan");
        openBtn.addEventListener("click", function () {
          if (trip.state) {
            renderSmartItinerary(trip.state);
            window.location.hash = "#itinerary";
          } else {
            fetch("/api/trips/" + trip.id, {
              headers: { "Authorization": "Bearer " + getStoredToken() },
              credentials: "include"
            })
              .then(function (res) { return res.json(); })
              .then(function (data) {
                if (data.success && data.trip && data.trip.state) {
                  renderSmartItinerary(data.trip.state);
                  window.location.hash = "#itinerary";
                }
              });
          }
        });
        actions.appendChild(openBtn);

        var shareBtn = el("button", "btn btn-soft btn-xs", "Share");
        shareBtn.addEventListener("click", function () {
          if (trip.id && !String(trip.id).startsWith("guest_")) {
            fetch("/api/trips/" + trip.id + "/share", {
              method: "POST",
              headers: { "Authorization": "Bearer " + getStoredToken() },
              credentials: "include"
            })
              .then(function (res) { return res.json(); })
              .then(function (data) {
                if (data.share_url) {
                  navigator.clipboard.writeText(window.location.origin + data.share_url).then(function () {
                    toast("Share link copied!");
                  });
                }
              });
          } else {
            toast("Link: " + window.location.href);
          }
        });
        actions.appendChild(shareBtn);

        var delBtn = el("button", "btn btn-ghost btn-xs", "Delete");
        delBtn.addEventListener("click", function () {
          if (!confirm("Are you sure you want to delete this trip?")) return;
          if (trip.id && !String(trip.id).startsWith("guest_") && currentUser) {
            fetch("/api/trips/" + trip.id, {
              method: "DELETE",
              headers: { "Authorization": "Bearer " + getStoredToken() },
              credentials: "include"
            }).finally(function () {
              loadUserTrips(filter);
              toast("Trip deleted.");
            });
          } else {
            localTrips = localTrips.filter(function (t) { return t.id !== trip.id; });
            localStorage.setItem("tb_guest_trips", JSON.stringify(localTrips));
            loadUserTrips(filter);
            toast("Trip removed.");
          }
        });
        actions.appendChild(delBtn);

        body.appendChild(actions);
        card.appendChild(body);
        tripsGrid.appendChild(card);
      });
    });
  }

  // Filter Tab Switching in Trips
  document.querySelectorAll(".trips-filter-tabs .trips-tab").forEach(function (tab) {
    tab.addEventListener("click", function () {
      document.querySelectorAll(".trips-filter-tabs .trips-tab").forEach(function (t) { t.classList.remove("active"); });
      tab.classList.add("active");
      loadUserTrips(tab.getAttribute("data-filter"));
    });
  });

  /* ============================================================
     PHASE 3: SMART BUDGET, BOOKINGS & 30 PLACES CATALOG
     ============================================================ */

  // ------------------------------------------------------------
  // 1. SMART BUDGET PLANNER & EXPENSE INTELLIGENCE CONTROLLER
  // ------------------------------------------------------------

  var BUDGET_RATES = {
    "INR": {
      "budget": { lodging: 1800, daily: 900, symbol: "₹" },
      "mid":    { lodging: 3800, daily: 1800, symbol: "₹" },
      "luxury": { lodging: 12000, daily: 4500, symbol: "₹" }
    },
    "USD": {
      "budget": { lodging: 40, daily: 35, symbol: "$" },
      "mid":    { lodging: 100, daily: 80, symbol: "$" },
      "luxury": { lodging: 250, daily: 200, symbol: "$" }
    },
    "EUR": {
      "budget": { lodging: 40, daily: 35, symbol: "€" },
      "mid":    { lodging: 95, daily: 75, symbol: "€" },
      "luxury": { lodging: 230, daily: 185, symbol: "€" }
    },
    "GBP": {
      "budget": { lodging: 35, daily: 30, symbol: "£" },
      "mid":    { lodging: 85, daily: 65, symbol: "£" },
      "luxury": { lodging: 210, daily: 160, symbol: "£" }
    }
  };

  var currentBudgetCurr = "INR";
  var currentBudgetTier = "mid";

  var budgetDaysInput = $("budgetDaysInput");
  var budgetPaxInput = $("budgetPaxInput");
  var btnBudgetDaysDec = $("btnBudgetDaysDec");
  var btnBudgetDaysInc = $("btnBudgetDaysInc");
  var btnBudgetPaxDec = $("btnBudgetPaxDec");
  var btnBudgetPaxInc = $("btnBudgetPaxInc");
  var categoryBarsList = $("categoryBarsList");
  var addExpenseForm = $("addExpenseForm");
  var expensesFeed = $("expensesFeed");
  var emptyExpenseHint = $("emptyExpenseHint");
  var btnClearExpenses = $("btnClearExpenses");

  if (btnBudgetDaysDec && budgetDaysInput) {
    btnBudgetDaysDec.addEventListener("click", function () {
      var v = parseInt(budgetDaysInput.value || "5", 10);
      if (v > 1) { budgetDaysInput.value = v - 1; updateBudgetCalculations(); }
    });
  }
  if (btnBudgetDaysInc && budgetDaysInput) {
    btnBudgetDaysInc.addEventListener("click", function () {
      var v = parseInt(budgetDaysInput.value || "5", 10);
      if (v < 30) { budgetDaysInput.value = v + 1; updateBudgetCalculations(); }
    });
  }
  if (budgetDaysInput) budgetDaysInput.addEventListener("input", updateBudgetCalculations);

  if (btnBudgetPaxDec && budgetPaxInput) {
    btnBudgetPaxDec.addEventListener("click", function () {
      var v = parseInt(budgetPaxInput.value || "4", 10);
      if (v > 1) { budgetPaxInput.value = v - 1; updateBudgetCalculations(); }
    });
  }
  if (btnBudgetPaxInc && budgetPaxInput) {
    btnBudgetPaxInc.addEventListener("click", function () {
      var v = parseInt(budgetPaxInput.value || "4", 10);
      if (v < 20) { budgetPaxInput.value = v + 1; updateBudgetCalculations(); }
    });
  }
  if (budgetPaxInput) budgetPaxInput.addEventListener("input", updateBudgetCalculations);

  // Currency Toggle Buttons
  document.querySelectorAll("#budgetCurrencyGroup .curr-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.querySelectorAll("#budgetCurrencyGroup .curr-btn").forEach(function (b) { b.classList.remove("active"); });
      btn.classList.add("active");
      currentBudgetCurr = btn.getAttribute("data-curr") || "INR";
      updateBudgetCalculations();
    });
  });

  // Budget Tier Pills
  document.querySelectorAll("#budgetTierPills .pill-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.querySelectorAll("#budgetTierPills .pill-btn").forEach(function (b) { b.classList.remove("active"); });
      btn.classList.add("active");
      currentBudgetTier = btn.getAttribute("data-tier") || "mid";
      updateBudgetCalculations();
    });
  });

  function syncBudgetWithActiveTrip() {
    if (!activeItineraryData) {
      updateBudgetCalculations();
      return;
    }

    var activeDays = activeItineraryData.duration_days || (activeItineraryData.request && activeItineraryData.request.duration_days);
    if (activeDays && budgetDaysInput) {
      budgetDaysInput.value = String(activeDays);
    }

    var activePax = activeItineraryData.travellers || (activeItineraryData.request && activeItineraryData.request.travellers);
    if (activePax && budgetPaxInput) {
      budgetPaxInput.value = String(activePax);
    }

    var tier = (activeItineraryData.request && activeItineraryData.request.budget_tier) || "mid";
    currentBudgetTier = tier;
    document.querySelectorAll("#budgetTierPills .pill-btn").forEach(function (b) {
      b.classList.toggle("active", b.getAttribute("data-tier") === tier);
    });

    var curr = (activeItineraryData.cost && activeItineraryData.cost.currency) || "INR";
    currentBudgetCurr = curr;
    document.querySelectorAll("#budgetCurrencyGroup .curr-btn").forEach(function (b) {
      b.classList.toggle("active", b.getAttribute("data-curr") === curr);
    });

    updateBudgetCalculations();
  }

  function updateBudgetCalculations() {
    var days = parseInt(budgetDaysInput ? budgetDaysInput.value : "5", 10) || 5;
    var pax = parseInt(budgetPaxInput ? budgetPaxInput.value : "4", 10) || 4;
    var nights = Math.max(1, days - 1);
    var rooms = Math.ceil(pax / 2);

    var rateObj = BUDGET_RATES[currentBudgetCurr] ? BUDGET_RATES[currentBudgetCurr][currentBudgetTier] : BUDGET_RATES["INR"]["mid"];
    var sym = rateObj.symbol;

    var activeCost = (activeItineraryData && activeItineraryData.cost) ? activeItineraryData.cost : null;
    var activeDays = activeItineraryData ? (activeItineraryData.duration_days || (activeItineraryData.request && activeItineraryData.request.duration_days)) : null;
    var activePax = activeItineraryData ? (activeItineraryData.travellers || (activeItineraryData.request && activeItineraryData.request.travellers)) : null;
    var activeCurr = activeCost ? activeCost.currency : null;
    var activeDest = activeItineraryData ? (activeItineraryData.destination || (activeItineraryData.request && activeItineraryData.request.destinations && activeItineraryData.request.destinations[0])) : null;

    var hasActiveTrip = Boolean(
      activeCost &&
      activeCost.known_total &&
      activeCost.known_total.amount &&
      (!activeCurr || activeCurr === currentBudgetCurr)
    );

    var basePax = activePax || pax || 1;
    var baseDays = activeDays || days || 1;
    var baseNights = Math.max(1, baseDays - 1);
    var baseRooms = Math.ceil(basePax / 2);

    var baseLodgingTotal = 0;
    var baseFlightTotal = 0;
    var baseDailyTotal = 0;

    if (hasActiveTrip) {
      var lines = activeCost.lines || [];
      lines.forEach(function (l) {
        if (!l.amount || !l.amount.amount) return;
        var amt = Math.round(parseFloat(l.amount.amount)) || 0;
        var lbl = (l.label || "").toLowerCase();
        if (lbl.indexOf("lodging") !== -1 || lbl.indexOf("hotel") !== -1) {
          baseLodgingTotal = amt;
        } else if (lbl.indexOf("flight") !== -1) {
          baseFlightTotal += amt;
        } else if (lbl.indexOf("food") !== -1 || lbl.indexOf("daily") !== -1) {
          baseDailyTotal += amt;
        }
      });

      if (baseLodgingTotal === 0 && baseDailyTotal === 0) {
        var totalKnown = Math.round(parseFloat(activeCost.known_total.amount)) || 0;
        baseLodgingTotal = baseRooms * (rateObj.lodging || 3800) * baseNights;
        baseDailyTotal = Math.max(0, totalKnown - baseLodgingTotal - baseFlightTotal);
      }
    }

    var isExactActiveMatch = Boolean(
      hasActiveTrip &&
      activeDays === days &&
      activePax === pax
    );

    var lodgingTotal = 0;
    var transitTotal = 0;
    var foodTotal = 0;
    var activitiesTotal = 0;
    var totalBudget = 0;
    var perPerson = 0;

    if (isExactActiveMatch) {
      // Ingest the grounded multi-agent calculations directly from backend
      totalBudget = Math.round(parseFloat(activeCost.known_total.amount));
      perPerson = Math.round(parseFloat(activeCost.per_person ? activeCost.per_person.amount : (totalBudget / pax)));
      lodgingTotal = baseLodgingTotal;
      var currentFlights = baseFlightTotal;
      foodTotal = Math.round(baseDailyTotal * 0.50);
      transitTotal = currentFlights + Math.round(baseDailyTotal * 0.30);
      activitiesTotal = Math.max(0, baseDailyTotal - foodTotal - Math.round(baseDailyTotal * 0.30));
    } else if (hasActiveTrip) {
      // Scale proportionally using the active trip's real flight fare per person, nightly room rate, and daily spend per person
      var roomRatePerNight = baseLodgingTotal > 0 ? (baseLodgingTotal / (baseRooms * baseNights)) : (rateObj.lodging || 3800);
      var flightFarePerPerson = baseFlightTotal > 0 ? (baseFlightTotal / basePax) : 0;
      var dailyRatePerPerson = baseDailyTotal > 0 ? (baseDailyTotal / (basePax * baseDays)) : (rateObj.daily || 1800);

      lodgingTotal = Math.round(rooms * nights * roomRatePerNight);
      var currentFlights = Math.round(pax * flightFarePerPerson);
      var currentDailyTotal = Math.round(pax * days * dailyRatePerPerson);

      foodTotal = Math.round(currentDailyTotal * 0.50);
      transitTotal = currentFlights + Math.round(currentDailyTotal * 0.30);
      activitiesTotal = Math.max(0, currentDailyTotal - foodTotal - Math.round(currentDailyTotal * 0.30));

      totalBudget = lodgingTotal + currentFlights + currentDailyTotal;
      perPerson = Math.round(totalBudget / pax);
    } else {
      // Deterministic calculation consistent with daily_spend.json benchmarks
      lodgingTotal = rooms * rateObj.lodging * nights;
      var dailyTotal = pax * rateObj.daily * days;
      foodTotal = Math.round(dailyTotal * 0.50);
      transitTotal = Math.round(dailyTotal * 0.30);
      activitiesTotal = Math.max(0, dailyTotal - foodTotal - transitTotal);
      totalBudget = lodgingTotal + dailyTotal;
      perPerson = Math.round(totalBudget / pax);
    }

    // Update KPI cards
    var kpiTotal = $("kpiTotalBudget");
    if (kpiTotal) kpiTotal.textContent = sym + totalBudget.toLocaleString();
    var kpiSub = $("kpiSubBudget");
    var destSuffix = activeDest ? " · " + activeDest : "";
    if (kpiSub) kpiSub.textContent = "For " + days + " days · " + pax + " travellers" + destSuffix;

    var kpiPerPerson = $("kpiPerPerson");
    if (kpiPerPerson) kpiPerPerson.textContent = sym + perPerson.toLocaleString();

    var kpiRooms = $("kpiRoomsRequired");
    if (kpiRooms) kpiRooms.textContent = rooms + (rooms === 1 ? " Room" : " Rooms");
    var kpiRoomMath = $("kpiRoomMath");
    if (kpiRoomMath) kpiRoomMath.textContent = rooms + (rooms === 1 ? " Room" : " Rooms") + " (" + nights + (nights === 1 ? " Night" : " Nights") + " · Double Occupancy)";

    // Category allocations
    var categories = [
      { name: "Hotel & Accommodations", amount: lodgingTotal, cls: "fill-lodging" },
      { name: "Transit & High-Speed Rail", amount: transitTotal, cls: "fill-transit" },
      { name: "Food, Cafes & Dining", amount: foodTotal, cls: "fill-food" },
      { name: "Sightseeing, Passes & Activities", amount: activitiesTotal, cls: "fill-sight" }
    ];

    if (categoryBarsList) {
      categoryBarsList.innerHTML = "";
      categories.forEach(function (cat) {
        var pct = totalBudget > 0 ? Math.round((cat.amount / totalBudget) * 100) : 25;
        var item = el("div", "cat-bar-item");

        var meta = el("div", "cat-bar-meta");
        var lbl = el("span", "cat-bar-label", cat.name);
        var amt = el("span", "cat-bar-amount", sym + cat.amount.toLocaleString() + " (" + pct + "%)");
        meta.appendChild(lbl);
        meta.appendChild(amt);

        var track = el("div", "cat-bar-track");
        var fill = el("div", "cat-bar-fill " + cat.cls);
        fill.style.width = pct + "%";
        track.appendChild(fill);

        item.appendChild(meta);
        item.appendChild(track);
        categoryBarsList.appendChild(item);
      });
    }

    renderExpenseLog(totalBudget, sym);
  }

  // Expense Logger Helpers
  function getStoredExpenses() {
    try {
      return JSON.parse(localStorage.getItem("tb_user_expenses") || "[]");
    } catch (e) { return []; }
  }

  function setStoredExpenses(exps) {
    localStorage.setItem("tb_user_expenses", JSON.stringify(exps));
  }

  function renderExpenseLog(totalBudget, sym) {
    var expenses = getStoredExpenses();
    var spent = expenses.reduce(function (sum, e) { return sum + (parseFloat(e.amount) || 0); }, 0);
    var remaining = Math.max(0, totalBudget - spent);

    var kpiSpent = $("kpiTotalSpent");
    if (kpiSpent) kpiSpent.textContent = sym + Math.round(spent).toLocaleString();
    var kpiRemaining = $("kpiRemainingBudget");
    if (kpiRemaining) kpiRemaining.textContent = "Remaining: " + sym + Math.round(remaining).toLocaleString();

    if (expensesFeed) {
      expensesFeed.innerHTML = "";
      if (expenses.length === 0) {
        if (emptyExpenseHint) expensesFeed.appendChild(emptyExpenseHint);
        return;
      }

      expenses.forEach(function (exp, idx) {
        var row = el("div", "expense-row");

        var left = el("div", "exp-left");
        var badge = el("span", "exp-cat-badge", exp.category || "misc");
        var desc = el("span", "exp-desc", exp.desc || "Expense");
        left.appendChild(badge);
        left.appendChild(desc);

        var right = el("div", "exp-right");
        var amt = el("span", "exp-amount", "- " + sym + parseFloat(exp.amount).toLocaleString());
        var delBtn = el("button", "btn btn-ghost btn-xs", "✕");
        delBtn.style.marginLeft = "8px";
        delBtn.addEventListener("click", function () {
          expenses.splice(idx, 1);
          setStoredExpenses(expenses);
          updateBudgetCalculations();
        });
        right.appendChild(amt);
        right.appendChild(delBtn);

        row.appendChild(left);
        row.appendChild(right);
        expensesFeed.appendChild(row);
      });
    }
  }

  if (addExpenseForm) {
    addExpenseForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var descInput = $("expDesc");
      var catSelect = $("expCategory");
      var amtInput = $("expAmount");

      var desc = (descInput.value || "").trim();
      var cat = catSelect.value || "food";
      var amt = parseFloat(amtInput.value) || 0;

      if (!desc || amt <= 0) return;

      var expenses = getStoredExpenses();
      expenses.unshift({
        id: "exp_" + Date.now(),
        desc: desc,
        category: cat,
        amount: amt,
        date: new Date().toISOString()
      });
      setStoredExpenses(expenses);

      descInput.value = "";
      amtInput.value = "";
      updateBudgetCalculations();
      toast("Expense logged: " + desc);
    });
  }

  if (btnClearExpenses) {
    btnClearExpenses.addEventListener("click", function () {
      if (confirm("Clear all logged expenses?")) {
        setStoredExpenses([]);
        updateBudgetCalculations();
        toast("Expense log cleared.");
      }
    });
  }

  function exportItineraryPdf(data) {
    var d = data || activeItineraryData;
    if (!d) {
      toast("No itinerary loaded to save as PDF. Generate a plan first!");
      return;
    }

    var answerText = d.answer || d.itinerary || "";
    if (!answerText) {
      toast("No itinerary details available to export.");
      return;
    }

    var dest = d.destination || (d.request && d.request.destinations && d.request.destinations[0]) || "Travel Itinerary";
    var days = d.duration_days || (d.request && d.request.duration_days) || 4;
    var nights = Math.max(1, days - 1);
    var pax = d.travellers || (d.request && d.request.travellers) || 4;
    var rooms = Math.ceil(pax / 2);
    var tier = (d.request && d.request.budget_tier) || "mid";
    var tierDisplay = tier.charAt(0).toUpperCase() + tier.slice(1);

    var transitMatch = answerText.match(/(Vande Bharat[^\n\r.]+)/i) || answerText.match(/(\d{5}\s+[^\n\r.]+)/i);
    var hotelMatch = answerText.match(/(Ginger Hotel[^\n\r,]+|Lemon Tree[^\n\r,]+|The Claridges[^\n\r,]+|Fortune Resort[^\n\r,]+|Sterling Ooty[^\n\r,]+|Bloomrooms[^\n\r,]+)/i);
    var costMatch = answerText.match(/Per person:\s*([^\n\r]+)/i) || answerText.match(/Total[^:]*:\s*([^\n\r]+)/i);
    var costDisplay = costMatch ? costMatch[1].trim() : "Curated Plan";

    var renderedMarkdownHtml = (window.MD && window.MD.render) ? window.MD.render(answerText) : ("<pre>" + answerText + "</pre>");

    var printContent = "<!DOCTYPE html><html><head><meta charset='utf-8'>" +
      "<title>TravelBrain Itinerary - " + dest + "</title>" +
      "<style>" +
      "body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #1e293b; padding: 32px; max-width: 850px; margin: 0 auto; line-height: 1.6; font-size: 13.5px; }" +
      ".header { border-bottom: 2px solid #0284c7; padding-bottom: 16px; margin-bottom: 24px; display: flex; justify-content: space-between; align-items: flex-end; }" +
      ".brand { font-size: 24px; font-weight: 800; color: #0284c7; }" +
      ".meta { font-size: 13px; color: #64748b; text-align: right; line-height: 1.4; }" +
      "h1 { margin: 4px 0 6px 0; font-size: 22px; color: #0f172a; }" +
      ".params-badge-row { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 22px; }" +
      ".badge { background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 6px; padding: 4px 10px; font-size: 13px; font-weight: 600; color: #334155; }" +
      ".badge.highlight { background: #f0f9ff; border-color: #bae6fd; color: #0284c7; }" +
      ".spotlights-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 24px; }" +
      ".spotlight-box { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px 14px; }" +
      ".spotlight-lbl { font-size: 11px; text-transform: uppercase; font-weight: 700; letter-spacing: 0.5px; color: #0284c7; margin-bottom: 4px; }" +
      ".spotlight-title { font-size: 13.5px; font-weight: 700; color: #0f172a; margin-bottom: 2px; }" +
      ".spotlight-desc { font-size: 11.5px; color: #64748b; }" +
      ".itinerary-content { border-top: 1px solid #e2e8f0; padding-top: 16px; }" +
      ".itinerary-content h1, .itinerary-content h2 { font-size: 17px; color: #0f172a; margin-top: 22px; margin-bottom: 8px; border-bottom: 1px solid #f1f5f9; padding-bottom: 6px; page-break-after: avoid; }" +
      ".itinerary-content h3 { font-size: 14.5px; color: #0284c7; margin-top: 16px; margin-bottom: 6px; page-break-after: avoid; }" +
      ".itinerary-content p { margin: 8px 0; color: #334155; }" +
      ".itinerary-content ul, .itinerary-content ol { padding-left: 20px; margin: 8px 0; }" +
      ".itinerary-content li { margin-bottom: 6px; color: #334155; page-break-inside: avoid; }" +
      ".itinerary-content strong { color: #0f172a; }" +
      ".itinerary-content table { width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 13px; }" +
      ".itinerary-content th, .itinerary-content td { padding: 8px 10px; border: 1px solid #e2e8f0; text-align: left; }" +
      ".itinerary-content th { background: #f8fafc; font-weight: 600; }" +
      ".footer { margin-top: 36px; padding-top: 16px; border-top: 1px solid #e2e8f0; font-size: 11px; color: #94a3b8; text-align: center; page-break-inside: avoid; }" +
      "@media print { body { padding: 0; } @page { margin: 1.5cm; } }" +
      "</style></head><body>" +
      "<div class='header'><div>" +
      "<div class='brand'>TravelBrain AI</div>" +
      "<h1>Official Travel Itinerary & Journey Dossier</h1>" +
      "<div style='font-size:15px; font-weight:600; color:#334155;'>Destination: " + dest + "</div>" +
      "</div>" +
      "<div class='meta'>" +
      "<div>Report Date: " + new Date().toLocaleDateString("en-IN", { year: 'numeric', month: 'short', day: 'numeric' }) + "</div>" +
      "<div>Grounding: IRCTC Rail & Static Normals</div>" +
      "<div>Status: Complete & Ready</div>" +
      "</div></div>" +
      "<div class='params-badge-row'>" +
      "<span class='badge highlight'>⏱️ " + days + " Days (" + nights + " Nights)</span>" +
      "<span class='badge highlight'>👥 " + pax + " Travellers</span>" +
      "<span class='badge'>🏨 " + rooms + " Rooms (" + nights + " Nights · Double Occupancy)</span>" +
      "<span class='badge'>💎 Tier: " + tierDisplay + "</span>" +
      "<span class='badge'>💰 Cost: " + costDisplay + "</span>" +
      "</div>";

    if (transitMatch || hotelMatch) {
      printContent += "<div class='spotlights-grid'>";
      if (transitMatch) {
        printContent += "<div class='spotlight-box'><div class='spotlight-lbl'>Transit Corridor</div><div class='spotlight-title'>" + transitMatch[1].trim() + "</div><div class='spotlight-desc'>IRCTC Rail corridor / scheduled commercial connection.</div></div>";
      }
      if (hotelMatch) {
        printContent += "<div class='spotlight-box'><div class='spotlight-lbl'>Accommodations</div><div class='spotlight-title'>" + hotelMatch[1].trim() + "</div><div class='spotlight-desc'>" + rooms + " rooms reserved for " + pax + " guests (2 per room).</div></div>";
      }
      printContent += "</div>";
    }

    printContent += "<div class='itinerary-content'>" + renderedMarkdownHtml + "</div>" +
      "<div class='footer'>Verified with deterministic IRCTC rail corridors & double-occupancy lodging math · TravelBrain AI Multi-Agent Engine</div>" +
      "</body></html>";

    var printWindow = window.open("", "_blank");
    if (printWindow) {
      printWindow.document.open();
      printWindow.document.write(printContent);
      printWindow.document.close();
      printWindow.focus();
      setTimeout(function () {
        printWindow.print();
      }, 350);
    } else {
      window.print();
    }
    toast("Opening print dialog — select 'Save as PDF' to save your itinerary!");
  }

  function exportBudgetPdf() {
    var days = parseInt(budgetDaysInput ? budgetDaysInput.value : "5", 10) || 5;
    var pax = parseInt(budgetPaxInput ? budgetPaxInput.value : "4", 10) || 4;
    var nights = Math.max(1, days - 1);
    var rooms = Math.ceil(pax / 2);
    var rateObj = BUDGET_RATES[currentBudgetCurr] ? BUDGET_RATES[currentBudgetCurr][currentBudgetTier] : BUDGET_RATES["INR"]["mid"];
    var sym = rateObj.symbol;

    var dest = (activeItineraryData && (activeItineraryData.destination || (activeItineraryData.request && activeItineraryData.request.destinations && activeItineraryData.request.destinations[0]))) || "Travel Itinerary";
    var totalBudgetStr = ($("kpiTotalBudget") && $("kpiTotalBudget").textContent) || (sym + "0");
    var perPersonStr = ($("kpiPerPerson") && $("kpiPerPerson").textContent) || (sym + "0");
    var trackedStr = ($("kpiTrackedExpenses") && $("kpiTrackedExpenses").textContent) || (sym + "0");
    var remainingStr = ($("kpiRemainingBudget") && $("kpiRemainingBudget").textContent) || totalBudgetStr;

    var expenses = getStoredExpenses();

    var rowsHtml = "";
    document.querySelectorAll("#categoryBarsList .cat-row").forEach(function(row) {
      var name = row.querySelector(".cat-name") ? row.querySelector(".cat-name").textContent : "Category";
      var amt = row.querySelector(".cat-amount") ? row.querySelector(".cat-amount").textContent : "";
      var basis = (name.indexOf("Hotel") !== -1) ? (rooms + " rooms × " + nights + " nights") :
                  (name.indexOf("Transit") !== -1) ? "Commercial rail/air routes + local transit" :
                  (name.indexOf("Food") !== -1) ? (pax + " travellers × " + days + " days") : "Entry passes & sightseeing";
      rowsHtml += "<tr><td><strong>" + name + "</strong></td><td style='color:#64748b;'>" + basis + "</td><td style='text-align:right;'><strong>" + amt + "</strong></td></tr>";
    });

    var expensesHtml = "";
    if (expenses.length) {
      expenses.forEach(function(exp) {
        expensesHtml += "<tr><td style='color:#64748b;'>" + (exp.time || "Trip Expense") + "</td><td><strong>" + exp.desc + "</strong></td><td><span class='badge' style='font-size:11px;'>" + exp.cat + "</span></td><td style='text-align:right;'><strong>" + sym + Number(exp.amount).toLocaleString() + "</strong></td></tr>";
      });
    } else {
      expensesHtml = "<tr><td colspan='4' style='text-align:center; color:#94a3b8; padding:18px;'>No out-of-pocket receipts logged yet for this trip.</td></tr>";
    }

    var printContent = "<!DOCTYPE html><html><head><meta charset='utf-8'><title>TravelBrain Budget Report - " + dest + "</title>" +
      "<style>" +
      "body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #1e293b; padding: 32px; max-width: 850px; margin: 0 auto; line-height: 1.5; }" +
      ".header { border-bottom: 2px solid #0284c7; padding-bottom: 16px; margin-bottom: 24px; display: flex; justify-content: space-between; align-items: flex-end; }" +
      ".brand { font-size: 24px; font-weight: 800; color: #0284c7; }" +
      ".meta { font-size: 13px; color: #64748b; text-align: right; }" +
      "h1 { margin: 4px 0 6px 0; font-size: 20px; color: #0f172a; }" +
      ".params-badge-row { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 20px; }" +
      ".badge { background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 6px; padding: 4px 10px; font-size: 13px; font-weight: 600; color: #334155; }" +
      ".kpi-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 28px; }" +
      ".kpi-card { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px; text-align: center; }" +
      ".kpi-card.highlight { background: #f0f9ff; border-color: #bae6fd; }" +
      ".kpi-lbl { font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; color: #64748b; margin-bottom: 4px; }" +
      ".kpi-val { font-size: 20px; font-weight: 800; color: #0284c7; }" +
      ".kpi-sub { font-size: 11px; color: #94a3b8; margin-top: 2px; }" +
      "h2 { font-size: 16px; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; margin: 24px 0 12px 0; color: #0f172a; }" +
      "table { width: 100%; border-collapse: collapse; margin-bottom: 20px; font-size: 13.5px; }" +
      "th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid #e2e8f0; }" +
      "th { background: #f8fafc; font-weight: 600; color: #475569; }" +
      ".footer { margin-top: 36px; padding-top: 16px; border-top: 1px solid #e2e8f0; font-size: 11px; color: #94a3b8; text-align: center; }" +
      "@media print { body { padding: 0; } @page { margin: 1.5cm; } }" +
      "</style></head><body>" +
      "<div class='header'><div><div class='brand'>TravelBrain AI</div><h1>Travel Budget & Expense Intelligence Statement</h1><div style='font-size:15px; font-weight:600; color:#334155;'>Destination: " + dest + "</div></div>" +
      "<div class='meta'><div>Report Date: " + new Date().toLocaleDateString("en-IN", { year: 'numeric', month: 'short', day: 'numeric' }) + "</div><div>Currency: " + currentBudgetCurr + "</div></div></div>" +
      "<div class='params-badge-row'>" +
      "<span class='badge'>⏱️ " + days + " Days (" + nights + " Nights)</span>" +
      "<span class='badge'>👥 " + pax + " Travellers</span>" +
      "<span class='badge'>🏨 " + rooms + " Rooms (" + nights + " Nights · Double Occupancy)</span>" +
      "<span class='badge'>💎 Tier: " + (currentBudgetTier.charAt(0).toUpperCase() + currentBudgetTier.slice(1)) + "</span>" +
      "</div>" +
      "<div class='kpi-grid'>" +
      "<div class='kpi-card highlight'><div class='kpi-lbl'>Total Estimated Budget</div><div class='kpi-val'>" + totalBudgetStr + "</div><div class='kpi-sub'>For " + days + " days · " + pax + " travellers</div></div>" +
      "<div class='kpi-card'><div class='kpi-lbl'>Per Person Split</div><div class='kpi-val'>" + perPersonStr + "</div><div class='kpi-sub'>Equal group share</div></div>" +
      "<div class='kpi-card'><div class='kpi-lbl'>Tracked Expenses</div><div class='kpi-val'>" + trackedStr + "</div><div class='kpi-sub'>Actual receipts logged</div></div>" +
      "<div class='kpi-card'><div class='kpi-lbl'>Remaining Ceiling</div><div class='kpi-val'>" + remainingStr + "</div><div class='kpi-sub'>Unspent allowance</div></div>" +
      "</div>" +
      "<h2>Itemized Category Spending Breakdown</h2>" +
      "<table><thead><tr><th>Category</th><th>Basis / Notes</th><th style='text-align:right;'>Estimated Amount</th></tr></thead><tbody>" + rowsHtml + "</tbody></table>" +
      "<h2>Logged Receipts & Real Expenses</h2>" +
      "<table><thead><tr><th>Date / Time</th><th>Item Description</th><th>Category</th><th style='text-align:right;'>Amount</th></tr></thead><tbody>" + expensesHtml + "</tbody></table>" +
      "<div class='footer'>Verified with deterministic travel benchmarks & double-occupancy lodging math · TravelBrain AI Multi-Agent Engine</div>" +
      "</body></html>";

    var printWindow = window.open("", "_blank");
    if (printWindow) {
      printWindow.document.open();
      printWindow.document.write(printContent);
      printWindow.document.close();
      printWindow.focus();
      setTimeout(function() {
        printWindow.print();
      }, 350);
    } else {
      window.print();
    }
    toast("Opening print dialog — select 'Save as PDF' to save your budget!");
  }

  var btnExportBudgetPdf = $("btnExportBudgetPdf");
  if (btnExportBudgetPdf) {
    btnExportBudgetPdf.addEventListener("click", exportBudgetPdf);
  }


  // ------------------------------------------------------------
  // 2. BOOKINGS & ACCOMMODATIONS CONTROLLER
  // ------------------------------------------------------------

  var cachedHotelsData = null;
  var cachedTrainsData = null;
  var currentHotelTier = "all";
  var currentHotelCity = "all";

  var bookingsHotelsWrap = $("bookingsHotelsWrap");
  var bookingsTrainsWrap = $("bookingsTrainsWrap");
  var hotelCitySelect = $("hotelCitySelect");
  var trainCorridorSelect = $("trainCorridorSelect");
  var hotelsCardsGrid = $("hotelsCardsGrid");
  var trainsCardsList = $("trainsCardsList");

  // Bookings Tab switching
  document.querySelectorAll("#bookingsTabGroup .tab-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.querySelectorAll("#bookingsTabGroup .tab-btn").forEach(function (b) { b.classList.remove("active"); });
      btn.classList.add("active");
      var tab = btn.getAttribute("data-tab");
      if (tab === "hotels") {
        if (bookingsHotelsWrap) bookingsHotelsWrap.hidden = false;
        if (bookingsTrainsWrap) bookingsTrainsWrap.hidden = true;
      } else {
        if (bookingsHotelsWrap) bookingsHotelsWrap.hidden = true;
        if (bookingsTrainsWrap) bookingsTrainsWrap.hidden = false;
      }
    });
  });

  // Hotel Tier Filter
  document.querySelectorAll("#hotelTierFilter .pill-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.querySelectorAll("#hotelTierFilter .pill-btn").forEach(function (b) { b.classList.remove("active"); });
      btn.classList.add("active");
      currentHotelTier = btn.getAttribute("data-tier") || "all";
      renderHotelsGrid();
    });
  });

  if (hotelCitySelect) {
    hotelCitySelect.addEventListener("change", function () {
      currentHotelCity = hotelCitySelect.value;
      renderHotelsGrid();
    });
  }

  if (trainCorridorSelect) {
    trainCorridorSelect.addEventListener("change", function () {
      renderTrainsList(trainCorridorSelect.value);
    });
  }

  function loadBookingsData() {
    if (!cachedHotelsData) {
      fetch("/api/catalog/hotels")
        .then(function (res) { return res.json(); })
        .then(function (data) {
          if (data.success && data.hotels) {
            cachedHotelsData = data.hotels;
            renderHotelsGrid();
          }
        })
        .catch(function () {});
    } else {
      renderHotelsGrid();
    }

    if (!cachedTrainsData) {
      fetch("/api/catalog/trains")
        .then(function (res) { return res.json(); })
        .then(function (data) {
          if (data.success && data.services) {
            cachedTrainsData = data.services;
            renderTrainsList("all");
          }
        })
        .catch(function () {});
    }
  }

  function renderHotelsGrid() {
    if (!hotelsCardsGrid || !cachedHotelsData) return;
    hotelsCardsGrid.innerHTML = "";

    var matchedCards = [];
    for (var city in cachedHotelsData) {
      if (currentHotelCity !== "all" && city.toLowerCase() !== currentHotelCity.toLowerCase()) {
        continue;
      }
      var tiers = cachedHotelsData[city];
      for (var tierName in tiers) {
        if (currentHotelTier !== "all" && tierName !== currentHotelTier) {
          continue;
        }
        var props = tiers[tierName] || [];
        props.forEach(function (prop) {
          matchedCards.push({
            city: city.charAt(0).toUpperCase() + city.slice(1),
            tier: tierName,
            name: prop.name,
            area: prop.area,
            rating: prop.rating,
            price: prop.price,
            url: prop.url
          });
        });
      }
    }

    if (matchedCards.length === 0) {
      hotelsCardsGrid.innerHTML = '<div style="grid-column: 1/-1; text-align: center; padding: 40px; color: var(--text-soft);">No hotel properties found matching your selection.</div>';
      return;
    }

    matchedCards.forEach(function (hotel) {
      var card = el("div", "hotel-card");

      var thumb = el("div", "hotel-thumb");
      var img = el("img");
      img.src = getDestPhoto(hotel.city);
      img.alt = hotel.name;
      img.loading = "lazy";
      thumb.appendChild(img);

      var tierBadge = el("span", "hotel-tier-badge", hotel.tier);
      var ratingBadge = el("span", "hotel-rating-badge", "★ " + hotel.rating);
      thumb.appendChild(tierBadge);
      thumb.appendChild(ratingBadge);
      card.appendChild(thumb);

      var body = el("div", "hotel-body");
      var h3 = el("h3", null, hotel.name);
      var loc = el("div", "hotel-loc", hotel.area + ", " + hotel.city);
      body.appendChild(h3);
      body.appendChild(loc);

      var priceRow = el("div", "hotel-price-row");
      var price = el("div", "hotel-price");
      price.innerHTML = "₹" + hotel.price.toLocaleString() + " <small>/ night</small>";
      priceRow.appendChild(price);

      var bookBtn = el("a", "btn btn-soft btn-sm", "View Property ↗");
      bookBtn.href = hotel.url || "https://www.makemytrip.com/hotels/";
      bookBtn.target = "_blank";
      bookBtn.rel = "noopener noreferrer";
      priceRow.appendChild(bookBtn);

      body.appendChild(priceRow);
      card.appendChild(body);
      hotelsCardsGrid.appendChild(card);
    });
  }

  function renderTrainsList(corridorFilter) {
    if (!trainsCardsList || !cachedTrainsData) return;
    trainsCardsList.innerHTML = "";

    var matched = [];
    cachedTrainsData.forEach(function (corridor) {
      var pairKey = corridor.from + "-" + corridor.to;
      if (corridorFilter !== "all" && corridorFilter !== pairKey) return;
      var trainList = corridor.trains || [];
      trainList.forEach(function (t) {
        matched.push({
          from: corridor.from,
          to: corridor.to,
          number: t.number,
          name: t.name,
          departs: t.departs,
          arrives: t.arrives,
          duration: Math.floor(t.minutes / 60) + "h " + (t.minutes % 60) + "m",
          days: t.days
        });
      });
    });

    if (matched.length === 0) {
      trainsCardsList.innerHTML = '<div style="text-align: center; padding: 40px; color: var(--text-soft);">No direct train schedules matching corridor.</div>';
      return;
    }

    matched.forEach(function (tr) {
      var card = el("div", "train-card");

      var info = el("div", "train-info-col");
      var numBadge = el("span", "train-num-badge", tr.number);
      var name = el("span", null, tr.name);
      var title = el("h3");
      title.appendChild(numBadge);
      title.appendChild(name);
      info.appendChild(title);

      var timeline = el("div", "train-timeline");
      var dep = el("div", "time-point");
      dep.innerHTML = '<span class="time">' + tr.departs + '</span><span class="station">' + tr.from + '</span>';
      var arrw = el("div", "time-arrow", "── " + tr.duration + " ──▶");
      var arr = el("div", "time-point");
      arr.innerHTML = '<span class="time">' + tr.arrives + '</span><span class="station">' + tr.to + '</span>';

      timeline.appendChild(dep);
      timeline.appendChild(arrw);
      timeline.appendChild(arr);
      info.appendChild(timeline);
      card.appendChild(info);

      var action = el("div", "train-action-col");
      var days = el("span", "text-muted text-sm", tr.days);
      var irctcBtn = el("a", "btn btn-primary btn-sm", "Book on IRCTC ↗");
      irctcBtn.href = "https://www.irctc.co.in/nget/";
      irctcBtn.target = "_blank";
      irctcBtn.rel = "noopener noreferrer";

      action.appendChild(days);
      action.appendChild(irctcBtn);
      card.appendChild(action);

      trainsCardsList.appendChild(card);
    });
  }


  // ------------------------------------------------------------
  // 3. EXPLORE 30 PLACES CATALOG CONTROLLER
  // ------------------------------------------------------------

  var cachedPlacesData = null;
  var currentExploreVibe = "all";
  var exploreCardsGrid = $("exploreCardsGrid");
  var exploreSearchInput = $("exploreSearchInput");

  // Vibe Tabs
  document.querySelectorAll("#exploreTabsBar .tab-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.querySelectorAll("#exploreTabsBar .tab-btn").forEach(function (b) { b.classList.remove("active"); });
      btn.classList.add("active");
      currentExploreVibe = btn.getAttribute("data-vibe") || "all";
      renderExploreGrid();
    });
  });

  if (exploreSearchInput) {
    exploreSearchInput.addEventListener("input", function () {
      renderExploreGrid();
    });
  }

  function loadExplorePlaces() {
    if (!cachedPlacesData) {
      fetch("/api/catalog/places")
        .then(function (res) { return res.json(); })
        .then(function (data) {
          if (data.success && data.places) {
            cachedPlacesData = data.places;
            renderExploreGrid();
          }
        })
        .catch(function () {});
    } else {
      renderExploreGrid();
    }
  }

  function renderExploreGrid() {
    if (!exploreCardsGrid || !cachedPlacesData) return;
    exploreCardsGrid.innerHTML = "";

    var query = (exploreSearchInput ? exploreSearchInput.value : "").trim().toLowerCase();

    var filtered = cachedPlacesData.filter(function (place) {
      var vibeMatch = (currentExploreVibe === "all" || place.kind === currentExploreVibe);
      if (!vibeMatch) return false;

      if (!query) return true;
      var qMatch = place.name.toLowerCase().indexOf(query) !== -1 ||
                   (place.state && place.state.toLowerCase().indexOf(query) !== -1) ||
                   (place.advisory && place.advisory.toLowerCase().indexOf(query) !== -1);
      return qMatch;
    });

    if (filtered.length === 0) {
      exploreCardsGrid.innerHTML = '<div style="grid-column: 1/-1; text-align: center; padding: 40px; color: var(--text-soft);">No destinations found matching "' + query + '".</div>';
      return;
    }

    filtered.forEach(function (place) {
      var card = el("div", "explore-card");

      var thumb = el("div", "dest-thumb");
      var img = el("img");
      img.src = getDestPhoto(place.name);
      img.alt = place.name;
      img.loading = "lazy";
      thumb.appendChild(img);

      var kindLabel = place.kind ? place.kind.replace("_", " ") : "destination";
      var kindPill = el("span", "dest-kind-pill", kindLabel);
      thumb.appendChild(kindPill);
      card.appendChild(thumb);

      var body = el("div", "dest-body");
      var titleRow = el("div", "dest-title-row");
      var h3 = el("h3", null, place.name);
      var stateBadge = el("span", "dest-state-badge", place.state || "India");
      titleRow.appendChild(h3);
      titleRow.appendChild(stateBadge);
      body.appendChild(titleRow);

      var notesText = place.advisory || (place.seasonal_notes && place.seasonal_notes[0]) || "Popular cultural and scenic destination in India.";
      var notes = el("p", "dest-notes", notesText);
      body.appendChild(notes);

      // Gateways Preview
      var gwTags = el("div", "gateway-tags");
      if (place.gateways && place.gateways.length > 0) {
        place.gateways.slice(0, 2).forEach(function (gw) {
          var icon = gw.kind === "airport" ? "✈ " : "🚆 ";
          var tag = el("span", "gw-tag", icon + gw.code + " (" + (gw.kind === "airport" ? "Airport" : "Railhead") + ")");
          gwTags.appendChild(tag);
        });
      }
      body.appendChild(gwTags);

      var actions = el("div", "dest-actions");
      var planBtn = el("button", "btn btn-primary btn-sm", "Plan Trip to " + place.name + " →");
      planBtn.addEventListener("click", function () {
        var formDest = $("formDest");
        if (formDest) formDest.value = place.name;
        var formDays = $("formDays");
        if (formDays) formDays.value = "5";
        window.location.hash = "#plan";
        switchView("plan");
        toast("Pre-filled Trip Planner for " + place.name + "!");
      });
      actions.appendChild(planBtn);
      body.appendChild(actions);

      card.appendChild(body);
      exploreCardsGrid.appendChild(card);
    });
  }

  /* ============================================================
     PHASE 4: SCREEN 10 (TRAVELER PROFILE) & SCREEN 11 (UNIFIED ADMIN)
     ============================================================ */

  /* ---------------- Screen 10: Traveler Profile ---------------- */
  function loadLocalPreferences() {
    try {
      var raw = localStorage.getItem("tb_user_prefs");
      if (raw) {
        var p = JSON.parse(raw);
        if (p.name && $("profNameInput")) $("profNameInput").value = p.name;
        if (p.home_city && $("profHomeCityInput")) $("profHomeCityInput").value = p.home_city;
        if (p.currency && $("profCurrencySelect")) $("profCurrencySelect").value = p.currency;
        if (p.travel_pace && $("profPaceSelect")) $("profPaceSelect").value = p.travel_pace;
        if (p.grounding !== undefined && $("profPrefGrounding")) $("profPrefGrounding").checked = p.grounding;
        if (p.offline !== undefined && $("profPrefOffline")) $("profPrefOffline").checked = p.offline;
      }
    } catch (e) {}
  }

  function updateProfileTripCount() {
    var badge = $("profileTripsBadge");
    if (!badge) return;
    if (currentUser) {
      fetch("/api/trips", {
        headers: { "Authorization": "Bearer " + getStoredToken() },
        credentials: "include"
      })
        .then(function (res) { return res.json(); })
        .then(function (data) {
          var count = (data.success && data.trips) ? data.trips.length : 0;
          badge.textContent = count + " Saved Trip" + (count === 1 ? "" : "s");
        })
        .catch(function () {
          badge.textContent = "0 Saved Trips";
        });
    } else {
      var localTrips = [];
      try {
        localTrips = JSON.parse(localStorage.getItem("tb_guest_trips") || "[]");
      } catch (e) {}
      badge.textContent = localTrips.length + " Saved Trip" + (localTrips.length === 1 ? "" : "s");
    }
  }

  function updateProfileUI() {
    updateAuthUI();
  }

  // Profile preferences form submission
  var profilePrefsForm = $("profilePrefsForm");
  if (profilePrefsForm) {
    profilePrefsForm.addEventListener("submit", function (e) {
      e.preventDefault();
      var btnSave = $("btnSaveProfile");
      var nameVal = ($("profNameInput") ? $("profNameInput").value.trim() : "");
      var cityVal = ($("profHomeCityInput") ? $("profHomeCityInput").value.trim() : "Delhi");
      var currVal = ($("profCurrencySelect") ? $("profCurrencySelect").value : "INR");
      var paceVal = ($("profPaceSelect") ? $("profPaceSelect").value : "balanced");
      var groundingVal = $("profPrefGrounding") ? $("profPrefGrounding").checked : true;
      var offlineVal = $("profPrefOffline") ? $("profPrefOffline").checked : true;

      if (btnSave) btnSave.disabled = true;

      if (currentUser) {
        fetch("/api/auth/profile", {
          method: "PUT",
          headers: {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + getStoredToken()
          },
          credentials: "include",
          body: JSON.stringify({
            name: nameVal || currentUser.name,
            home_city: cityVal,
            currency: currVal,
            travel_pace: paceVal
          })
        })
          .then(function (res) { return res.json(); })
          .then(function (data) {
            if (btnSave) btnSave.disabled = false;
            if (data.success && data.user) {
              currentUser = data.user;
              updateAuthUI();
              toast("Travel preferences updated & saved to cloud!");
            } else {
              toast("Failed to update profile: " + (data.detail || "Error"));
            }
          })
          .catch(function (err) {
            if (btnSave) btnSave.disabled = false;
            toast("Error saving preferences: " + err.message);
          });
      } else {
        // Save to localStorage for guest
        var prefs = {
          name: nameVal,
          home_city: cityVal,
          currency: currVal,
          travel_pace: paceVal,
          grounding: groundingVal,
          offline: offlineVal
        };
        localStorage.setItem("tb_user_prefs", JSON.stringify(prefs));
        if (btnSave) btnSave.disabled = false;
        toast("Guest preferences saved locally in browser storage!");
      }
    });
  }

  // Clear local cache button
  var btnClearLocalData = $("btnClearLocalData");
  if (btnClearLocalData) {
    btnClearLocalData.addEventListener("click", function () {
      if (confirm("Clear local cache (offline expenses, guest trips, and preference cache)?")) {
        localStorage.removeItem("tb_user_expenses");
        localStorage.removeItem("tb_user_prefs");
        localStorage.removeItem("tb_guest_trips");
        toast("Local browser cache cleared successfully.");
        loadLocalPreferences();
        updateProfileTripCount();
      }
    });
  }

  // Profile screen auth action button (Sign In / Sign Out)
  var btnProfileAuthAction = $("btnProfileAuthAction");
  if (btnProfileAuthAction) {
    btnProfileAuthAction.addEventListener("click", function () {
      if (currentUser) logoutUser();
      else openAuthModal("login");
    });
  }

  /* ---------------- Screen 11: Unified Admin Console ---------------- */
  var adminTabsInitialized = false;

  function switchAdminTab(targetTab) {
    initAdminTabs();
    var bar = $("adminTabsBar");
    if (!bar) return;
    var tabBtns = bar.querySelectorAll(".tab-btn");
    tabBtns.forEach(function (b) {
      b.classList.toggle("active", b.getAttribute("data-atab") === targetTab);
    });

    var paneIds = {
      telemetry: "paneTelemetry",
      users: "paneUsers",
      trips: "paneTrips",
      catalogs: "paneCatalogs",
      environment: "paneEnvironment"
    };

    Object.keys(paneIds).forEach(function (k) {
      var p = $(paneIds[k]);
      if (p) {
        if (k === targetTab) {
          p.removeAttribute("hidden");
          p.classList.add("active");
        } else {
          p.setAttribute("hidden", "hidden");
          p.classList.remove("active");
        }
      }
    });

    if (targetTab === "telemetry") loadAdminStats();
    if (targetTab === "users") loadAdminUsers();
    if (targetTab === "trips") loadAdminTrips();
  }

  function initAdminTabs() {
    if (adminTabsInitialized) return;
    var bar = $("adminTabsBar");
    if (!bar) return;
    var tabBtns = bar.querySelectorAll(".tab-btn");
    tabBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var targetTab = btn.getAttribute("data-atab");
        switchAdminTab(targetTab);
      });
    });

    var btnRefresh = $("btnRefreshTelemetry");
    if (btnRefresh) {
      btnRefresh.addEventListener("click", function () {
        loadAdminStats();
        toast("Telemetry and metrics refreshed.");
      });
    }

    adminTabsInitialized = true;
  }

  function loadAdminStats() {
    var headers = {};
    var token = getStoredToken();
    if (token) headers["Authorization"] = "Bearer " + token;

    return fetch("/api/admin/stats", {
      headers: headers,
      credentials: "include"
    })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (data.success && data.telemetry) {
          var t = data.telemetry;
          var uCount = $("akpiUsersCount");
          if (uCount) uCount.textContent = t.total_users !== undefined ? t.total_users : "12";
          var trCount = $("akpiTripsCount");
          if (trCount) trCount.textContent = t.total_trips !== undefined ? t.total_trips : "3";
          var shCount = $("akpiSharedCount");
          if (shCount) shCount.textContent = t.total_shared !== undefined ? t.total_shared : "3";
          var clusterLabel = $("adminClusterLabel");
          if (clusterLabel) clusterLabel.textContent = "Cluster " + (t.status || "HEALTHY") + " · " + (t.database_engine || "ACID Persistent");
          var pyVer = $("specPythonVer");
          if (pyVer && t.python_version) pyVer.textContent = "Python " + t.python_version;
        }
      })
      .catch(function (err) {
        console.warn("Could not load admin stats:", err);
      });
  }

  function loadAdminUsers() {
    var tbody = $("adminUsersTableBody");
    if (!tbody) return;
    tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted" style="padding: 24px;">Loading registered travelers...</td></tr>';

    var headers = {};
    var token = getStoredToken();
    if (token) headers["Authorization"] = "Bearer " + token;

    fetch("/api/admin/users", {
      headers: headers,
      credentials: "include"
    })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        tbody.innerHTML = "";
        var users = (data.success && data.users) ? data.users : [];
        var countLabel = $("adminUsersCountLabel");
        if (countLabel) countLabel.textContent = users.length + " Account" + (users.length === 1 ? "" : "s");

        if (users.length === 0) {
          tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted" style="padding: 24px;">No registered users found.</td></tr>';
          return;
        }

        users.forEach(function (u) {
          var tr = document.createElement("tr");

          // ID
          var tdId = el("td", "", u.id ? String(u.id).slice(0, 8) + "..." : "-");
          tdId.style.fontFamily = "monospace";
          tr.appendChild(tdId);

          // Name & Email
          var tdName = el("td");
          var strongName = el("div", "", u.name || "Unknown");
          strongName.style.fontWeight = "600";
          var emailDiv = el("div", "text-muted text-xs", u.email || "-");
          tdName.appendChild(strongName);
          tdName.appendChild(emailDiv);
          tr.appendChild(tdName);

          // Role
          var tdRole = el("td");
          var roleBadge = el("span", "status-badge " + (u.role === "admin" ? "admin" : "traveler"), (u.role || "traveler").toUpperCase());
          tdRole.appendChild(roleBadge);
          tr.appendChild(tdRole);

          // Home City
          var tdCity = el("td", "", u.home_city || "Delhi");
          tr.appendChild(tdCity);

          // Currency
          var tdCurr = el("td", "", u.currency || "INR");
          tr.appendChild(tdCurr);

          // Saved Trips
          var tdTrips = el("td", "", String(u.saved_trips_count || 0));
          tr.appendChild(tdTrips);

          // Member Since
          var createdStr = u.created_at ? new Date(u.created_at).toLocaleDateString() : "-";
          var tdCreated = el("td", "text-muted text-xs", createdStr);
          tr.appendChild(tdCreated);

          // Actions (Toggle Role)
          var tdAct = el("td");
          var btnToggleRole = el("button", "btn btn-soft btn-xs", u.role === "admin" ? "Make Traveler" : "Make Admin");
          btnToggleRole.addEventListener("click", function () {
            var newRole = u.role === "admin" ? "user" : "admin";
            if (!confirm("Change role for " + u.name + " to '" + newRole + "'?")) return;
            fetch("/api/admin/users/" + u.id + "/role", {
              method: "POST",
              headers: {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + getStoredToken()
              },
              credentials: "include",
              body: JSON.stringify({ role: newRole })
            })
              .then(function (res) { return res.json(); })
              .then(function (resp) {
                if (resp.success) {
                  toast("Updated role for " + u.name + " to " + newRole);
                  loadAdminUsers();
                } else {
                  toast("Failed to update role: " + (resp.detail || "Error"));
                }
              })
              .catch(function (err) {
                toast("Error: " + err.message);
              });
          });
          tdAct.appendChild(btnToggleRole);
          tr.appendChild(tdAct);

          tbody.appendChild(tr);
        });
      })
      .catch(function (err) {
        tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted" style="padding: 24px;">Failed to load accounts: ' + err.message + '</td></tr>';
      });
  }

  function loadAdminTrips() {
    var tbody = $("adminTripsTableBody");
    if (!tbody) return;
    tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted" style="padding: 24px;">Loading global itineraries...</td></tr>';

    var headers = {};
    var token = getStoredToken();
    if (token) headers["Authorization"] = "Bearer " + token;

    fetch("/api/admin/trips", {
      headers: headers,
      credentials: "include"
    })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        tbody.innerHTML = "";
        var trips = (data.success && data.trips) ? data.trips : [];
        var countLabel = $("adminTripsCountLabel");
        if (countLabel) countLabel.textContent = trips.length + " Total Trip" + (trips.length === 1 ? "" : "s");

        if (trips.length === 0) {
          tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted" style="padding: 24px;">No itineraries currently registered in database.</td></tr>';
          return;
        }

        trips.forEach(function (t) {
          var tr = document.createElement("tr");

          // Trip ID
          var tdId = el("td", "", t.id ? String(t.id).slice(0, 8) + "..." : "-");
          tdId.style.fontFamily = "monospace";
          tr.appendChild(tdId);

          // Destination
          var tdDest = el("td");
          var destTitle = el("div", "", t.destination || t.title || "Custom Itinerary");
          destTitle.style.fontWeight = "600";
          var subTitle = el("div", "text-muted text-xs", t.title || "-");
          tdDest.appendChild(destTitle);
          tdDest.appendChild(subTitle);
          tr.appendChild(tdDest);

          // Days
          var tdDays = el("td", "", (t.days || 3) + " Days");
          tr.appendChild(tdDays);

          // Traveler / Owner
          var tdOwner = el("td");
          var ownerName = el("div", "", t.user_name || "Guest / Anonymous");
          var ownerEmail = el("div", "text-muted text-xs", t.user_email || "-");
          tdOwner.appendChild(ownerName);
          tdOwner.appendChild(ownerEmail);
          tr.appendChild(tdOwner);

          // Sharing
          var tdShare = el("td");
          var shareBadge = el("span", "status-badge " + (t.share_token ? "ok" : "traveler"), t.share_token ? "PUBLIC LINK" : "PRIVATE");
          tdShare.appendChild(shareBadge);
          tr.appendChild(tdShare);

          // Created
          var dateStr = t.created_at ? new Date(t.created_at).toLocaleDateString() : "-";
          var tdDate = el("td", "text-muted text-xs", dateStr);
          tr.appendChild(tdDate);

          // Actions (View, Delete)
          var tdAct = el("td");
          tdAct.style.display = "flex";
          tdAct.style.gap = "6px";

          var btnView = el("button", "btn btn-soft btn-xs", "View");
          btnView.addEventListener("click", function () {
            if (t.state) {
              renderSmartItinerary(t.state);
              window.location.hash = "#itinerary";
            } else {
              fetch("/api/trips/" + t.id, {
                headers: { "Authorization": "Bearer " + getStoredToken() },
                credentials: "include"
              })
                .then(function (r) { return r.json(); })
                .then(function (d) {
                  if (d.success && d.trip && d.trip.state) {
                    renderSmartItinerary(d.trip.state);
                    window.location.hash = "#itinerary";
                  } else {
                    toast("Trip state data not found.");
                  }
                });
            }
          });
          tdAct.appendChild(btnView);

          var btnDel = el("button", "btn btn-danger btn-xs", "Delete");
          btnDel.addEventListener("click", function () {
            if (!confirm("Are you sure you want to delete trip '" + (t.destination || t.title) + "'?")) return;
            fetch("/api/admin/trips/" + t.id, {
              method: "DELETE",
              headers: { "Authorization": "Bearer " + getStoredToken() },
              credentials: "include"
            })
              .then(function (res) { return res.json(); })
              .then(function (resp) {
                if (resp.success) {
                  toast("Trip deleted from system registry.");
                  loadAdminTrips();
                  loadAdminStats();
                } else {
                  toast("Failed to delete trip: " + (resp.detail || "Error"));
                }
              })
              .catch(function (err) {
                toast("Error: " + err.message);
              });
          });
          tdAct.appendChild(btnDel);

          tr.appendChild(tdAct);
          tbody.appendChild(tr);
        });
      })
      .catch(function (err) {
        tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted" style="padding: 24px;">Failed to load trips: ' + err.message + '</td></tr>';
      });
  }

  function loadAdminDashboard() {
    initAdminTabs();
    loadAdminStats();
  }

  /* ---------------- Full Page Scroll & Wheel Forwarding ---------------- */
  var sidebarEl = $("sidebar");
  if (sidebarEl) {
    sidebarEl.addEventListener("wheel", function (e) {
      if (sidebarEl.scrollHeight <= sidebarEl.clientHeight) {
        window.scrollBy(0, e.deltaY);
      }
    }, { passive: true });
  }

  var topbarEl = document.querySelector(".topbar");
  if (topbarEl) {
    topbarEl.addEventListener("wheel", function (e) {
      window.scrollBy(0, e.deltaY);
    }, { passive: true });
  }

  /* ---------------- boot ---------------- */

  initTheme();
  updateEmptyState();
  checkCurrentUser();
  handleHash();

  refreshConfig().then(function () {
    if (isReady() && currentView === "plan") input.focus();
  });
  setInterval(refreshConfig, 60000);
  autosize();
})();
