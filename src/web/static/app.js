/* ============================================
   A2IC -- Compagnon Agile IA -- Dashboard JS
   Vanilla JS, no framework, no build step.
   ============================================ */

(function () {
  "use strict";

  /* --- Constants ---
   * Error handling convention:
   *   silent  — swallow (status checks, localStorage ops)
   *   warn    — console.warn (non-critical fetches)
   *   toast   — showToast() to user (chat send failures, API errors)
   */
  var ANIMATION_DELAY_MS = 80;
  var STATUS_CHECK_INTERVAL_MS = 60000;
  var TOAST_DISPLAY_MS = 4000;
  var TOAST_FADE_MS = 300;
  var CHAT_INPUT_MAX_HEIGHT_PX = 128;

  /* --- State --- */
  var state = {
    isRunning: false,
    currentWorkflow: null,
    messages: [],
    runAllInProgress: false,
    chatSessionId: null,
    workflowMeta: null,
    appMode: "chat",
    chatMode: localStorage.getItem("agile-ai-chat-mode") || "general",
    selectedModel: localStorage.getItem("agile-ai-model"),
    chatList: [],
    activeChatId: null,
    workflowsDrawerOpen: false,
  };

  var STORAGE_KEY = "agile-ai-chat-history";
  var CHAT_LIST_KEY = "agile-ai-chat-list";
  var THEME_KEY = "agile-ai-theme";
  var CHAT_MODE_KEY = "agile-ai-chat-mode";
  var MODEL_KEY = "agile-ai-model";

  function userStorageKey() {
    var uid = window.__A2IC_USER_ID || "anon";
    return STORAGE_KEY + ":" + uid;
  }

  /* --- Info modal content (dashboard) --- */
  var INFO_MODAL_CONTENT = {
    help: {
      title: "Aide",
      body:
        '<h4>Bienvenue sur A2IC</h4>' +
        '<p>A2IC (Agile AI Companion) est votre assistant intelligent pour la gestion agile, ' +
        'un prototype pour les \u00e9quipes produit.</p>' +
        '<h4>Chat libre</h4>' +
        '<p>Posez n\u2019importe quelle question sur Scrum, la gestion de produit ou l\u2019agilit\u00e9. ' +
        'Utilisez les modes <strong>Expert Scrum</strong> ou <strong>Product Manager</strong> pour des r\u00e9ponses sp\u00e9cialis\u00e9es.</p>' +
        '<h4>Workflows</h4>' +
        '<p>Cliquez sur le bouton <strong>+</strong> pour ouvrir le tiroir de workflows et lancer :</p>' +
        '<ul>' +
        '<li>G\u00e9n\u00e9ration de <strong>personas</strong></li>' +
        '<li>Scoring <strong>RICE</strong></li>' +
        '<li>Cr\u00e9ation de <strong>user stories</strong></li>' +
        '<li>Revue du <strong>backlog</strong> Jira</li>' +
        '<li>R\u00e9daction de <strong>release notes</strong></li>' +
        '<li>Facilitation de <strong>r\u00e9trospectives</strong></li>' +
        '</ul>' +
        '<h4>Contact</h4>' +
        '<p>Pour toute question, contactez l\u2019administrateur de ce site.</p>'
    },
    about: {
      title: "\u00c0 propos d\u2019A2IC",
      body:
        '<h4>Agile AI Companion (A2IC)</h4>' +
        '<p><strong>Prototype</strong></p>' +
        '<p>A2IC est un compagnon IA con\u00e7u pour acc\u00e9l\u00e9rer les pratiques agiles et Scrum ' +
        'des \u00e9quipes tech. Il combine l\u2019intelligence artificielle (Claude, Anthropic) ' +
        'avec l\u2019int\u00e9gration Jira Cloud pour automatiser la g\u00e9n\u00e9ration d\u2019artefacts agiles.</p>' +
        '<h4>Auteur</h4>' +
        '<p><strong>Abdoulaye SOW</strong></p>' +
        '<h4>Technologies</h4>' +
        '<ul>' +
        '<li>Anthropic Claude API</li>' +
        '<li>Flask &amp; Python</li>' +
        '<li>Jira Cloud REST API v3</li>' +
        '<li>MongoDB Atlas</li>' +
        '</ul>'
    },
    privacy: {
      title: "Confidentialit\u00e9",
      body:
        '<h4>Donn\u00e9es collect\u00e9es</h4>' +
        '<p>Lors de votre utilisation d\u2019A2IC, nous collectons\u00a0:</p>' +
        '<ul>' +
        '<li>Votre adresse e-mail (authentification Google ou session invit\u00e9)</li>' +
        '<li>Les requ\u00eates envoy\u00e9es \u00e0 l\u2019IA (Anthropic API)</li>' +
        '<li>Votre nom, la date de vos connexions et vos conversations</li>' +
        '</ul>' +
        '<h4>Utilisation des donn\u00e9es</h4>' +
        '<ul>' +
        '<li>Les requ\u00eates sont transmises \u00e0 l\u2019<strong>API Anthropic</strong> pour g\u00e9n\u00e9rer du contenu agile.</li>' +
        '<li>Les artefacts sont envoy\u00e9s \u00e0 l\u2019<strong>API Jira Cloud</strong> uniquement sur votre demande.</li>' +
        '<li>Vos conversations sont enregistr\u00e9es pour que vous puissiez les reprendre.</li>' +
        '</ul>' +
        '<h4>Partage avec des tiers</h4>' +
        '<p>Aucune donn\u00e9e personnelle n\u2019est vendue ni partag\u00e9e avec des tiers en dehors des services mentionn\u00e9s ci-dessus.</p>' +
        '<h4>Conservation</h4>' +
        '<p>Si MongoDB est configur\u00e9, votre profil et vos conversations y restent apr\u00e8s la d\u00e9connexion. Vous pouvez supprimer chaque conversation. Pour supprimer votre profil, contactez l\u2019administrateur de ce site. Sans MongoDB, tout dispara\u00eet au red\u00e9marrage du serveur.</p>'
    },
    terms: {
      title: "Conditions d\u2019utilisation",
      body:
        '<h4>Acc\u00e8s autoris\u00e9</h4>' +
        '<p>L\u2019acc\u00e8s \u00e0 A2IC est r\u00e9serv\u00e9 aux utilisateurs disposant d\u2019un compte Google autoris\u00e9 ou d\u2019un code PIN valide fourni par un administrateur.</p>' +
        '<h4>Utilisation acceptable</h4>' +
        '<ul>' +
        '<li>Utilisez A2IC uniquement dans un cadre professionnel li\u00e9 \u00e0 la gestion agile.</li>' +
        '<li>Ne tentez pas de contourner les m\u00e9canismes d\u2019authentification.</li>' +
        '<li>Ne partagez pas votre code PIN avec des personnes non autoris\u00e9es.</li>' +
        '<li>Respectez les limites d\u2019utilisation de l\u2019API.</li>' +
        '</ul>' +
        '<h4>Contenu g\u00e9n\u00e9r\u00e9 par l\u2019IA</h4>' +
        '<p>Le contenu produit par A2IC est g\u00e9n\u00e9r\u00e9 par intelligence artificielle. ' +
        'Il est fourni <strong>\u00e0 titre indicatif</strong> et doit \u00eatre v\u00e9rifi\u00e9 par un humain avant toute utilisation en production.</p>' +
        '<h4>Limitation de responsabilit\u00e9</h4>' +
        '<p>A2IC est fourni \u00ab\u00a0tel quel\u00a0\u00bb, sans garantie d\u2019aucune sorte. ' +
        'Nous ne saurions \u00eatre tenus responsables de d\u00e9cisions prises sur la base du contenu g\u00e9n\u00e9r\u00e9.</p>' +
        '<h4>Contact</h4>' +
        '<p>Pour toute question relative \u00e0 ces conditions, contactez l\u2019administrateur de ce site.</p>'
    }
  };

  var EXPERT_MODES = {
    "general":         { label: "G\u00e9n\u00e9ral" },
    "scrum-master":    { label: "Expert Scrum" },
    "product-manager": { label: "Product Manager" },
  };

  /* --- DOM refs --- */
  var $ = function (sel) { return document.querySelector(sel); };
  var $$ = function (sel) { return document.querySelectorAll(sel); };

  /* --- Workflow metadata (French) --- */
  var WORKFLOW_TITLES = {
    "personas": "Personas",
    "rice": "RICE Scoring",
    "stories": "R\u00e9cits utilisateur",
    "backlog-review": "Revue du Backlog",
    "release-notes": "Notes de version",
    "retro": "Assistant Retro",
  };

  var WORKFLOW_ORDER = ["personas", "rice", "stories", "backlog-review", "release-notes", "retro"];

  /* ===========================================
     API Layer
     =========================================== */

  function checkStatus() {
    fetch("/api/status")
      .then(function (r) { return r.json(); })
      .then(function (data) {
        /* Update hidden status pills */
        var claudeDot = $("#status-claude .status-pill-dot");
        var jiraDot = $("#status-jira .status-pill-dot");
        if (claudeDot) claudeDot.className = "status-pill-dot " + (data.claude ? "connected" : "disconnected");
        if (jiraDot) jiraDot.className = "status-pill-dot " + (data.jira ? "connected" : "disconnected");

        if (data.jira && data.jira_user) {
          var jiraLabel = $("#status-jira .status-pill-label");
          if (jiraLabel) jiraLabel.textContent = "Jira (" + data.jira_user + ")";
        }

        /* Show status via toast on first load */
        if (!state._statusShown) {
          state._statusShown = true;
          var claudeStatus = data.claude ? "connect\u00e9" : "d\u00e9connect\u00e9";
          var jiraStatus = data.jira ? "connect\u00e9" : "d\u00e9connect\u00e9";
          showToast("Claude: " + claudeStatus + " | Jira: " + jiraStatus, data.claude && data.jira ? "success" : "error");
        }
      })
      .catch(function () {
        /* silently fail status check */
      });
  }

  function fetchWorkflowMeta() {
    return fetch("/api/workflows")
      .then(function (r) { return r.json(); })
      .then(function (data) {
        state.workflowMeta = data.workflows || {};
      })
      .catch(function (err) {
        console.warn("Failed to fetch workflow metadata:", err);
      });
  }

  function runWorkflow(name, pushToJira, params) {
    if (state.isRunning) return Promise.resolve();

    state.isRunning = true;
    state.currentWorkflow = name;

    var title = WORKFLOW_TITLES[name] || name;
    var jiraLabel = pushToJira ? " (+ Jira)" : "";

    /* Highlight sidebar button */
    var sideBtn = document.querySelector('.sidebar-btn[data-workflow="' + name + '"]');
    if (sideBtn) sideBtn.classList.add("is-running");

    /* Disable all sidebar buttons */
    setButtonsDisabled(true);

    /* User bubble */
    appendUserMessage("Lancer " + title + jiraLabel, true);

    /* Typing indicator */
    var typingEl = showTypingIndicator();
    var timerStart = Date.now();

    var reqBody = { push_to_jira: pushToJira };
    if (params && Object.keys(params).length) {
      reqBody.params = params;
    }

    return fetch("/api/workflows/" + name, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(reqBody),
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        removeTypingIndicator(typingEl);
        var elapsed = ((Date.now() - timerStart) / 1000).toFixed(1);

        if (res.ok && res.data.success) {
          appendAiMessage(name, res.data.data, elapsed);
          /* Show Jira result feedback */
          var jr = res.data.data && res.data.data.jira_result;
          if (jr) {
            if (jr.jira_keys && jr.jira_keys.length) {
              showToast("Jira : " + jr.jira_keys.join(", "), "success");
            }
            if (jr.jira_errors && jr.jira_errors.length) {
              jr.jira_errors.forEach(function (err) {
                showToast("Erreur Jira : " + err.substring(0, 120), "error");
              });
            }
          }
          if (res.data.usage) updateUsageBadge(res.data.usage);
          if (jr && jr.jira_errors && jr.jira_errors.length) {
            showToast("Contenu g\u00e9n\u00e9r\u00e9, mais Jira n'a pas tout accept\u00e9.", "error");
            return { success: false };
          }
          showToast("Workflow termin\u00e9 avec succ\u00e8s !", "success");
          return { success: true };
        } else {
          var msg = (res.data && res.data.error) || "Erreur inconnue";
          appendErrorMessage("Erreur : " + msg);
          showToast("Erreur : " + msg, "error");
          return { success: false };
        }
      })
      .catch(function (err) {
        removeTypingIndicator(typingEl);
        appendErrorMessage("Erreur r\u00e9seau : " + err.message);
        showToast("Erreur r\u00e9seau : " + err.message, "error");
        return { success: false };
      })
      .finally(function () {
        state.isRunning = false;
        state.currentWorkflow = null;
        if (sideBtn) sideBtn.classList.remove("is-running");
        setButtonsDisabled(false);
      });
  }

  function setButtonsDisabled(disabled) {
    $$(".sidebar-btn").forEach(function (btn) { btn.disabled = disabled; });
    var runAllBtn = $("#btn-run-all");
    if (runAllBtn) runAllBtn.disabled = disabled;
  }

  /* ===========================================
     Chat Timeline
     =========================================== */

  function getTimestamp() {
    var now = new Date();
    var h = String(now.getHours()).padStart(2, "0");
    var m = String(now.getMinutes()).padStart(2, "0");
    return h + ":" + m;
  }

  function appendUserMessage(text, isWorkflow) {
    var timeline = $("#chat-timeline");
    var msg = document.createElement("div");
    msg.className = "chat-message chat-message-user";
    msg._isWorkflow = Boolean(isWorkflow);
    msg.innerHTML =
      '<div class="a2ic-msg-body">' +
        '<div class="a2ic-msg-meta a2ic-msg-meta-user">Vous \u2022 ' + getTimestamp() + '</div>' +
        '<div class="chat-bubble"><p>' + escapeHtml(text) + '</p></div>' +
      '</div>';
    timeline.appendChild(msg);
    scrollToBottom();
    hideSuggestions();
    saveChatToStorage();
  }

  function showTypingIndicator() {
    var timeline = $("#chat-timeline");
    var msg = document.createElement("div");
    msg.className = "chat-message chat-message-ai chat-message-streaming";
    msg.innerHTML =
      '<div class="a2ic-msg-avatar">' +
        '<div class="a2ic-ai-avatar"><span class="material-symbols-outlined">psychology</span></div>' +
      '</div>' +
      '<div class="a2ic-msg-body">' +
        '<div class="a2ic-msg-meta">A2IC</div>' +
        '<div class="chat-bubble">' +
          '<div class="typing-indicator">' +
            '<span class="typing-dot"></span>' +
            '<span class="typing-dot"></span>' +
            '<span class="typing-dot"></span>' +
          '</div>' +
        '</div>' +
      '</div>';
    timeline.appendChild(msg);
    scrollToBottom();
    return msg;
  }

  function removeTypingIndicator(el) {
    if (el && el.parentNode) {
      el.parentNode.removeChild(el);
    }
  }

  function appendAiMessage(workflowName, data, elapsed) {
    var timeline = $("#chat-timeline");
    var msg = document.createElement("div");
    msg.className = "chat-message chat-message-ai";

    var renderers = {
      "personas": renderPersonas,
      "rice": renderRice,
      "stories": renderStories,
      "backlog-review": renderBacklogReview,
      "release-notes": renderReleaseNotes,
      "retro": renderRetro,
    };

    var renderer = renderers[workflowName];
    var contentHtml = renderer ? renderer(data) : "<pre>" + escapeHtml(JSON.stringify(data, null, 2)) + "</pre>";

    /* Append Jira result status if present */
    var jr = data && data.jira_result;
    if (jr) {
      contentHtml += '<div class="jira-status">';
      if (jr.jira_keys && jr.jira_keys.length) {
        contentHtml += '<div class="jira-keys">Jira : ' + jr.jira_keys.map(function (k) { return '<span class="jira-key">' + escapeHtml(k) + '</span>'; }).join(" ") + '</div>';
      }
      if (jr.jira_errors && jr.jira_errors.length) {
        contentHtml += '<div class="jira-errors">Erreurs Jira : ' + jr.jira_errors.map(function (e) { return '<span class="jira-error">' + escapeHtml(e.substring(0, 120)) + '</span>'; }).join("<br>") + '</div>';
      }
      contentHtml += '</div>';
    }

    /* Claude's answer can repeat hostile text from a Jira issue */
    contentHtml = sanitizeHtml(contentHtml);

    var title = WORKFLOW_TITLES[workflowName] || workflowName;
    msg.innerHTML =
      '<div class="a2ic-msg-avatar">' +
        '<div class="a2ic-ai-avatar"><span class="material-symbols-outlined">psychology</span></div>' +
      '</div>' +
      '<div class="a2ic-msg-body">' +
        '<div class="a2ic-msg-meta">A2IC \u2022 ' + getTimestamp() + '</div>' +
        '<div class="chat-bubble">' +
          '<div class="chat-bubble-content">' +
            '<h3>' + escapeHtml(title) + '</h3>' +
            contentHtml +
          '</div>' +
          '<div class="chat-bubble-meta">' +
            '<span class="timing-badge">G\u00e9n\u00e9r\u00e9 en ' + elapsed + 's</span>' +
            '<div class="chat-bubble-actions">' +
              '<button class="btn-copy" data-workflow="' + workflowName + '">Copier</button>' +
              '<button class="btn-export" data-format="json" data-workflow="' + workflowName + '">JSON</button>' +
              '<button class="btn-export" data-format="md" data-workflow="' + workflowName + '">MD</button>' +
            '</div>' +
          '</div>' +
        '</div>' +
        buildMessageActions(false) +
      '</div>';

    /* Store raw data for copy/export */
    msg._rawData = data;
    msg._workflowName = workflowName;

    timeline.appendChild(msg);

    /* Apply stagger delays to content children */
    var children = msg.querySelectorAll(".chat-bubble-content > *");
    children.forEach(function (child, i) {
      child.style.animationDelay = (i * ANIMATION_DELAY_MS / 1000) + "s";
    });

    scrollToBottom();
    saveChatToStorage();
  }

  function appendErrorMessage(text) {
    var timeline = $("#chat-timeline");
    var msg = document.createElement("div");
    msg.className = "chat-message chat-message-ai chat-message-error";
    msg.innerHTML =
      '<div class="a2ic-msg-avatar">' +
        '<div class="a2ic-ai-avatar"><span class="material-symbols-outlined">psychology</span></div>' +
      '</div>' +
      '<div class="a2ic-msg-body">' +
        '<div class="a2ic-msg-meta">A2IC</div>' +
        '<div class="chat-bubble"><p>' + escapeHtml(text) + '</p></div>' +
      '</div>';
    timeline.appendChild(msg);
    scrollToBottom();
    saveChatToStorage();
  }

  function scrollToBottom() {
    var timeline = $("#chat-timeline");
    requestAnimationFrame(function () {
      timeline.scrollTop = timeline.scrollHeight;
    });
  }

  function buildMessageActions(canRegenerate) {
    return '<div class="a2ic-message-actions">' +
      '<button class="a2ic-action-btn btn-copy" title="Copier"><span class="material-symbols-outlined">content_copy</span> Copier</button>' +
      '<button class="a2ic-action-btn a2ic-thumbs-btn" title="Utile"><span class="material-symbols-outlined">thumb_up</span></button>' +
      (canRegenerate
        ? '<button class="a2ic-action-btn a2ic-regenerate-btn" title="R\u00e9g\u00e9n\u00e9rer"><span class="material-symbols-outlined">refresh</span> R\u00e9g\u00e9n\u00e9rer</button>'
        : "") +
    '</div>';
  }

  function hideSuggestions() {
    var suggestions = $("#a2ic-suggestions");
    if (suggestions) suggestions.style.display = "none";
  }

  /* ===========================================
     Rich Markdown Rendering
     =========================================== */

  function sanitizeHtml(html) {
    if (typeof DOMPurify !== "undefined") {
      /* No images or forms: an address in them could send project data to another site */
      return DOMPurify.sanitize(html, {
        FORBID_TAGS: ["img", "picture", "video", "audio", "svg", "form", "input", "textarea", "select", "style"],
        FORBID_ATTR: ["background"]
      });
    }
    /* Fallback: strip all HTML tags when DOMPurify is unavailable */
    var tmp = document.createElement("div");
    tmp.textContent = html;
    return tmp.innerHTML;
  }

  /* Claude's own words may repeat hostile text: no links or buttons that hide or trigger others */
  function sanitizeAnswer(html) {
    if (typeof DOMPurify === "undefined") return sanitizeHtml(html);
    return DOMPurify.sanitize(html, {
      ALLOWED_TAGS: ["p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "strong", "em", "del", "ul", "ol", "li",
        "blockquote", "code", "pre", "a", "table", "thead", "tbody", "tr", "th", "td"],
      ALLOWED_ATTR: ["href", "title", "align", "start"],
      ALLOW_DATA_ATTR: false
    });
  }

  function renderMarkdown(text) {
    if (typeof marked !== "undefined" && marked.parse) {
      try {
        /* The sanitizer removes inputs, so show checklists as text */
        var html = marked.parse(text).replace(/<input[^>]*type="checkbox"[^>]*>/g, function (box) {
          return / checked/.test(box) ? "\u2611" : "\u2610";
        });
        return '<div class="md-content">' + sanitizeAnswer(html) + '</div>';
      } catch (e) {
        /* fallback to basic rendering */
      }
    }
    /* Fallback: basic regex rendering */
    var escaped = escapeHtml(text);
    return '<div class="md-content"><p>' + escaped
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*(.+?)\*/g, '<em>$1</em>')
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\n/g, '<br>') + '</p></div>';
  }

  function renderMarkdownInner(text) {
    var html = renderMarkdown(text);
    var temp = document.createElement("div");
    temp.innerHTML = html;
    var inner = temp.querySelector(".md-content");
    return inner ? inner.innerHTML : html;
  }

  /* ===========================================
     Free-form Chat (with streaming)
     =========================================== */

  function sendFreeMessage(text, isRegenerate) {
    if (state.isRunning || !text.trim()) return;

    state.isRunning = true;
    setButtonsDisabled(true);
    setChatInputEnabled(false);

    appendUserMessage(text.trim());

    var timerStart = Date.now();
    var typingEl = showTypingIndicator();

    fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text.trim(),
        session_id: state.chatSessionId,
        mode: state.chatMode,
        model: state.selectedModel,
        regenerate: Boolean(isRegenerate),
      }),
    })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        removeTypingIndicator(typingEl);
        var elapsed = ((Date.now() - timerStart) / 1000).toFixed(1);

        if (res.ok && res.data.success) {
          if (res.data.session_id) {
            state.chatSessionId = res.data.session_id;
            state.activeChatId = res.data.session_id;
          }
          appendFreeAiMessage(res.data.data.response, elapsed, res.data.data.tool_actions);
          if (res.data.usage) updateUsageBadge(res.data.usage);
        } else {
          var msg = (res.data && res.data.error) || "Erreur inconnue";
          appendErrorMessage("Erreur : " + msg);
          if (res.data && res.data.usage) updateUsageBadge(res.data.usage);
          if (!res.ok && res.data && res.data.error === "Limite atteinte") {
            showToast("Limite de requ\u00eates atteinte. Veuillez r\u00e9essayer plus tard.", "error");
          }
        }
      })
      .catch(function (err) {
        removeTypingIndicator(typingEl);
        appendErrorMessage("Erreur r\u00e9seau : " + err.message);
      })
      .finally(function () {
        finishChatSend();
      });
  }

  function finishChatSend() {
    state.isRunning = false;
    setButtonsDisabled(false);
    setChatInputEnabled(true);
    fetchChatList();
  }

  function renderToolActions(toolActions) {
    if (!toolActions || !toolActions.length) return "";
    var html = '<div class="tool-actions-container">';
    toolActions.forEach(function (action) {
      var result = action.result || {};
      if (action.is_error || result.error) {
        html += '<div class="tool-action tool-action-error">';
        html += '<span class="material-symbols-outlined">error</span> ';
        html += escapeHtml(result.error || "Erreur inconnue");
        html += '</div>';
      } else if (action.tool === "get_backlog" || action.tool === "get_issue") {
        html += '<div class="tool-action tool-action-info">';
        html += '<span class="material-symbols-outlined">inventory_2</span> ';
        if (action.tool === "get_backlog") {
          html += 'Backlog Jira lu (' + (result.count || 0) + ' issues)';
        } else {
          html += 'Issue lue : ' + escapeHtml(result.key || "") + ' \u2014 ' + escapeHtml(result.summary || "");
        }
        html += '</div>';
      } else if (result.proposal) {
        html += renderProposal(action.tool, result);
      }
    });
    html += '</div>';
    return html;
  }

  var PROPOSAL_TITLES = {
    "create_epic": "Cr\u00e9er un epic",
    "create_story": "Cr\u00e9er une story",
    "create_task": "Cr\u00e9er une t\u00e2che",
    "add_comment": "Ajouter un commentaire"
  };
  var PROPOSAL_FIELDS = {
    "issue_key": "Issue", "summary": "Titre", "parent_key": "Epic", "priority": "Priorit\u00e9",
    "description": "Description", "comment": "Commentaire"
  };

  /* A Jira write that waits for the user's click. The server signed its exact content. */
  function renderProposal(tool, result) {
    var html = '<div class="tool-action tool-action-info jira-proposal">';
    html += '<strong>' + escapeHtml(PROPOSAL_TITLES[tool] || tool) + ' dans Jira ?</strong>';
    Object.keys(PROPOSAL_FIELDS).forEach(function (key) {
      if (result.input && result.input[key]) {
        html += '<div class="jira-proposal-field"><em>' + PROPOSAL_FIELDS[key] + ' :</em> ' +
          escapeHtml(result.input[key]) + '</div>';
      }
    });
    if (result.labels && result.labels.length) {
      html += '<div class="jira-proposal-field"><em>\u00c9tiquettes :</em> ' + escapeHtml(result.labels.join(", ")) + '</div>';
    }
    if (tool === "create_story") {
      html += '<div class="jira-proposal-field">Si Jira refuse le type Story, une t\u00e2che est cr\u00e9\u00e9e.</div>';
    }
    html += '<div class="jira-proposal-actions">' +
      '<button class="jira-proposal-confirm" data-proposal="' + escapeHtml(result.proposal) + '">Confirmer</button>' +
      '<button class="jira-proposal-ignore">Ignorer</button></div></div>';
    return html;
  }

  function closeProposal(card, text, kind) {
    card.className = "tool-action tool-action-" + kind + (card.classList.contains("jira-decided") ? " jira-decided" : "");
    card.textContent = text;
    saveChatToStorage();
  }

  function confirmProposal(button) {
    var card = button.closest(".jira-proposal");
    if (!card) return;
    card.querySelectorAll("button").forEach(function (b) { b.disabled = true; });
    card.classList.add("jira-decided");
    fetch("/api/jira/confirm", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ proposal: button.getAttribute("data-proposal") }),
    })
      .then(function (r) { return r.json(); })
      .then(function (res) {
        if (!res.success) {
          closeProposal(card, "Erreur Jira : " + (res.error || "Erreur inconnue"), "error");
        } else if (res.tool === "add_comment") {
          closeProposal(card, "Commentaire ajout\u00e9 sur " + res.result.issue_key, "success");
        } else {
          closeProposal(card, res.result.type + " cr\u00e9\u00e9 : " + res.result.key + " \u2014 " + res.result.summary, "success");
        }
      })
      .catch(function (err) {
        closeProposal(card, "Pas de r\u00e9ponse (" + err.message + "). V\u00e9rifiez Jira avant de recommencer.", "error");
      });
  }

  function appendFreeAiMessage(text, elapsed, toolActions) {
    var timeline = $("#chat-timeline");
    var msg = document.createElement("div");
    msg.className = "chat-message chat-message-ai";

    var toolActionsHtml = renderToolActions(toolActions);

    msg.innerHTML =
      '<div class="a2ic-msg-avatar">' +
        '<div class="a2ic-ai-avatar"><span class="material-symbols-outlined">psychology</span></div>' +
      '</div>' +
      '<div class="a2ic-msg-body">' +
        '<div class="a2ic-msg-meta">A2IC \u2022 ' + getTimestamp() + '</div>' +
        '<div class="chat-bubble">' +
          toolActionsHtml +
          '<div class="chat-bubble-content md-content">' +
            renderMarkdownInner(text) +
          '</div>' +
          '<div class="chat-bubble-meta">' +
            '<span class="timing-badge">G\u00e9n\u00e9r\u00e9 en ' + elapsed + 's</span>' +
            '<div class="chat-bubble-actions">' +
              '<button class="btn-copy">Copier</button>' +
            '</div>' +
          '</div>' +
        '</div>' +
        buildMessageActions(true) +
      '</div>';

    msg._rawData = text;
    timeline.appendChild(msg);
    scrollToBottom();
    saveChatToStorage();
  }

  function setChatInputEnabled(enabled) {
    var input = $("#chat-input");
    var btn = $("#btn-send");
    if (input) input.disabled = !enabled;
    if (btn) btn.disabled = !enabled || !(input && input.value.trim());
  }

  /* ===========================================
     Run All -- Chain all 6 workflows (resilient)
     =========================================== */

  function runAll() {
    if (state.isRunning || state.runAllInProgress) return;
    state.runAllInProgress = true;

    var writers = WORKFLOW_ORDER.filter(function (name) {
      var box = document.querySelector('.sidebar-btn[data-workflow="' + name + '"] .jira-toggle');
      return box && box.checked;
    });
    if (writers.length && !window.confirm("\u00c9crire dans Jira pour : " +
        writers.map(function (name) { return WORKFLOW_TITLES[name] || name; }).join(", ") + " ?")) {
      state.runAllInProgress = false;
      return;
    }

    var queue = WORKFLOW_ORDER.slice();
    var succeeded = 0;
    var failed = 0;

    function next() {
      if (queue.length === 0) {
        state.runAllInProgress = false;
        var summary = succeeded + " r\u00e9ussi(s), " + failed + " \u00e9chou\u00e9(s)";
        if (failed === 0) {
          showToast("Tous les workflows sont termin\u00e9s ! " + summary, "success");
        } else {
          showToast("Workflows termin\u00e9s : " + summary, failed > succeeded ? "error" : "success");
        }
        return;
      }
      var name = queue.shift();
      var sideBtn = document.querySelector('.sidebar-btn[data-workflow="' + name + '"]');
      var toggle = sideBtn ? sideBtn.querySelector(".jira-toggle") : null;
      var pushToJira = toggle ? toggle.checked : false;
      runWorkflow(name, pushToJira)
        .then(function (result) {
          if (result && result.success) { succeeded++; } else { failed++; }
        })
        .catch(function () { failed++; })
        .finally(function () { next(); });
    }

    next();
  }

  /* ===========================================
     Copy to clipboard
     =========================================== */

  function copyBubbleContent(btn) {
    var bubble = btn.closest(".chat-message");
    if (!bubble) return;

    var text;
    if (bubble._rawData) {
      text = typeof bubble._rawData === "string"
        ? bubble._rawData
        : JSON.stringify(bubble._rawData, null, 2);
    } else {
      var content = bubble.querySelector(".chat-bubble-content");
      text = content ? content.innerText : "";
    }

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        var label = btn.querySelector(".material-symbols-outlined");
        if (label) {
          /* Update icon temporarily */
          var origText = btn.innerHTML;
          btn.innerHTML = '<span class="material-symbols-outlined">check</span> Copi\u00e9 !';
          setTimeout(function () { btn.innerHTML = origText; }, 1500);
        } else {
          var origLabel = btn.textContent;
          btn.textContent = "Copi\u00e9 !";
          setTimeout(function () { btn.textContent = origLabel; }, 1500);
        }
      });
    }
  }

  /* ===========================================
     Export / Download
     =========================================== */

  function downloadBlob(content, filename, mimeType) {
    var blob = new Blob([content], { type: mimeType });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  function exportAsJson(bubble) {
    if (!bubble || !bubble._rawData) return;
    var name = bubble._workflowName || "export";
    var content = JSON.stringify(bubble._rawData, null, 2);
    downloadBlob(content, "agile-ai-" + name + ".json", "application/json");
    showToast("Export JSON t\u00e9l\u00e9charg\u00e9", "success");
  }

  function exportAsMarkdown(bubble) {
    if (!bubble || !bubble._rawData) return;
    var name = bubble._workflowName || "export";
    var content = convertToMarkdown(name, bubble._rawData);
    downloadBlob(content, "agile-ai-" + name + ".md", "text/markdown");
    showToast("Export Markdown t\u00e9l\u00e9charg\u00e9", "success");
  }

  function _mdPersonas(data) {
    var md = "# " + WORKFLOW_TITLES["personas"] + "\n\n";
    (data.personas || []).forEach(function (p) {
      md += "## " + p.name + " -- " + p.role + "\n";
      md += "- Lieu : " + (p.location || "") + "\n";
      md += "- Appareil : " + (p.device || "") + "\n";
      md += "- Alphab\u00e9tisation : " + (p.literacy_level || "") + "\n";
      if (p.quote_fr) md += "\n> \"" + p.quote_fr + "\"\n";
      md += "\n**Objectifs:** " + (p.goals || []).join(", ") + "\n";
      md += "**Points de douleur:** " + (p.pain_points || []).join(", ") + "\n";
      md += "**Barri\u00e8res:** " + (p.barriers || []).join(", ") + "\n\n";
    });
    return md;
  }

  function _mdRice(data) {
    var md = "# " + WORKFLOW_TITLES["rice"] + "\n\n";
    md += "**M\u00e9trique North Star :** " + (data.north_star_metric || "") + "\n\n";
    if (data.north_star_description) md += data.north_star_description + "\n\n";
    md += "| # | Fonctionnalit\u00e9 | Port\u00e9e | Impact | Confiance | Effort | RICE |\n";
    md += "|---|----------------|--------|--------|-----------|--------|------|\n";
    (data.features || []).forEach(function (f, i) {
      md += "| " + (i + 1) + " | " + (f.name || "") + " | " + (f.reach || 0) +
        " | " + (f.impact || 0) + " | " + (f.confidence || 0) +
        " | " + (f.effort || 0) + " | " + formatScore(f.rice_score) + " |\n";
    });
    md += "\n";
    (data.features || []).forEach(function (f) {
      if (f.rationale) md += "- **" + (f.name || "") + "**: " + f.rationale + "\n";
    });
    return md;
  }

  function _mdStories(data) {
    var md = "# " + WORKFLOW_TITLES["stories"] + "\n\n";
    var epic = data.epic || {};
    md += "## \u00c9pique : " + (epic.summary || "") + "\n" + (epic.description || "") + "\n\n";
    (data.stories || []).forEach(function (s, i) {
      md += "### R\u00e9cit " + (i + 1) + " : " + (s.summary || "") + "\n";
      md += s.user_story + "\n\n";
      md += "**Crit\u00e8res d'acceptation :**\n";
      var acceptanceCriteria = s.acceptance_criteria || [];
      if (typeof acceptanceCriteria === "string") acceptanceCriteria = [acceptanceCriteria];
      acceptanceCriteria.forEach(function (c) { md += "- " + c + "\n"; });
      md += "\nPoints: " + (s.story_points || "?") + " | Priorit\u00e9 : " + (s.priority || "?") + "\n\n";
    });
    return md;
  }

  function _mdBacklogReview(data) {
    var md = "# " + WORKFLOW_TITLES["backlog-review"] + "\n\n";
    md += "**Score de sant\u00e9 :** " + (data.health_score || 0) + "/10 -- " + (data.health_label || "") + "\n\n";
    md += (data.summary || "") + "\n\n";
    if (data.strengths) {
      md += "## Points forts\n";
      data.strengths.forEach(function (s) { md += "- " + s + "\n"; });
      md += "\n";
    }
    if (data.improvements) {
      md += "## Am\u00e9liorations\n";
      data.improvements.forEach(function (imp) {
        md += "- **" + (imp.issue || "") + "** [" + (imp.priority || "") + "]: " + (imp.recommendation || "") + "\n";
      });
      md += "\n";
    }
    if (data.missing_stories && data.missing_stories.length) {
      md += "## Stories manquantes\n";
      data.missing_stories.forEach(function (m) {
        md += "- **" + (m.summary || "") + "**: " + (m.rationale || "") + "\n";
      });
      md += "\n";
    }
    var sprint = data.sprint_recommendation || {};
    if (sprint.sprint_goal) {
      md += "## Recommandation de sprint\n" + sprint.sprint_goal + "\n";
      if (sprint.suggested_issues) md += "- Issues : " + sprint.suggested_issues.join(", ") + "\n";
      if (sprint.capacity_warning) md += "- Attention : " + sprint.capacity_warning + "\n";
    }
    return md;
  }

  function _mdReleaseNotes(data) {
    var md = "# " + WORKFLOW_TITLES["release-notes"] + "\n\n";
    var notes = data.notes || {};
    ["agriculteurs", "stakeholders", "support"].forEach(function (audience) {
      var section = notes[audience] || {};
      md += "## " + (section.title || audience) + "\n";
      md += (section.intro || "") + "\n\n";
      (section.changes || []).forEach(function (c) { md += "- " + c + "\n"; });
      md += "\n";
      if (section.business_impact) md += "**Impact business :** " + section.business_impact + "\n\n";
      [["kpis_impacted", "KPIs impact\u00e9s"], ["breaking_changes", "Changements incompatibles"],
        ["known_issues", "Probl\u00e8mes connus"]].forEach(function (extra) {
        var items = section[extra[0]] || [];
        if (items.length) md += "**" + extra[1] + " :**\n\n- " + items.join("\n- ") + "\n\n";
      });
    });
    return md;
  }

  function _mdRetro(data) {
    var md = "# " + WORKFLOW_TITLES["retro"] + "\n\n";
    var ice = data.icebreaker || {};
    var retroLabels = {liked: "Appr\u00e9ci\u00e9", learned: "Appris", lacked: "Manqu\u00e9", longed_for: "Aspir\u00e9"};
    md += "## Brise-glace\n**" + (ice.question || "") + "**\n" + (ice.context || "") + "\n\n";
    ["liked", "learned", "lacked", "longed_for"].forEach(function (key) {
      md += "## " + (retroLabels[key] || key) + "\n";
      (data[key] || []).forEach(function (item) {
        md += "- **" + (item.item || "") + "**: " + (item.detail || "") + " (" + (item.who || "") + ")\n";
      });
      md += "\n";
    });
    if (data.discussion_topics && data.discussion_topics.length) {
      md += "## Sujets de discussion\n";
      data.discussion_topics.forEach(function (t) {
        md += "- " + (t.topic || "") + " (" + (t.time_minutes || "?") + " min)\n";
      });
      md += "\n";
    }
    if (data.action_items && data.action_items.length) {
      md += "## Actions\n";
      data.action_items.forEach(function (a) {
        md += "- " + (a.action || "") + " -- " + (a.owner || "") + " -- " + (a.deadline || "") + "\n";
      });
    }
    return md;
  }

  var _mdRenderers = {
    "personas": _mdPersonas,
    "rice": _mdRice,
    "stories": _mdStories,
    "backlog-review": _mdBacklogReview,
    "release-notes": _mdReleaseNotes,
    "retro": _mdRetro,
  };

  function convertToMarkdown(workflowName, data) {
    var renderer = _mdRenderers[workflowName];
    return renderer ? renderer(data) : JSON.stringify(data, null, 2);
  }

  /* ===========================================
     Chat Persistence (localStorage)
     =========================================== */

  function saveChatToStorage() {
    try {
      var timeline = $("#chat-timeline");
      if (!timeline) return;
      var messages = timeline.querySelectorAll(".chat-message:not(.chat-welcome):not(.chat-message-error)");
      var stored = [];
      messages.forEach(function (msg) {
        var type = msg.classList.contains("chat-message-user") ? "user" :
          msg.classList.contains("chat-message-error") ? "error" : "ai";
        var entry = { type: type };
        if (type === "user") {
          var p = msg.querySelector("p");
          entry.text = p ? p.textContent : "";
          entry.isWorkflow = Boolean(msg._isWorkflow);
        } else {
          entry.html = msg.querySelector(".chat-bubble").innerHTML;
          if (msg._rawData) {
            entry.rawData = msg._rawData;
          }
          if (msg._workflowName) {
            entry.workflowName = msg._workflowName;
          }
        }
        stored.push(entry);
      });
      /* Save to session-specific key for multi-chat, and also to default key */
      var payload = JSON.stringify({
        sessionId: state.chatSessionId,
        messages: stored,
      });
      localStorage.setItem(userStorageKey(), payload);
      if (state.chatSessionId) {
        localStorage.setItem(STORAGE_KEY + ":" + state.chatSessionId, payload);
      }
    } catch (e) {
      /* localStorage may be full or unavailable */
    }
  }

  function showStoredMessages(messages) {
    var timeline = $("#chat-timeline");
    messages.forEach(function (entry) {
      var msg = document.createElement("div");
      if (entry.type === "user") {
        msg.className = "chat-message chat-message-user";
        msg._isWorkflow = Boolean(entry.isWorkflow);
        msg.innerHTML =
          '<div class="a2ic-msg-body">' +
            '<div class="chat-bubble"><p>' + escapeHtml(entry.text || "") + '</p></div>' +
          '</div>';
      } else {
        msg.className = "chat-message chat-message-ai";
        msg.innerHTML =
          '<div class="a2ic-msg-avatar">' +
            '<div class="a2ic-ai-avatar"><span class="material-symbols-outlined">psychology</span></div>' +
          '</div>' +
          '<div class="a2ic-msg-body">' +
            '<div class="chat-bubble">' + sanitizeHtml(entry.html || "") + '</div>' +
          '</div>';
        if (entry.rawData) msg._rawData = entry.rawData;
        if (entry.workflowName) msg._workflowName = entry.workflowName;
      }
      msg.style.animation = "none";
      timeline.appendChild(msg);
    });
    hideSuggestions();
    scrollToBottom();
  }

  function restoreChatFromStorage() {
    try {
      var raw = localStorage.getItem(userStorageKey());
      if (!raw) return;
      var data = JSON.parse(raw);
      if (!data.messages || !data.messages.length) return;
      data.messages = data.messages.filter(function (entry) { return entry.type !== "error"; });
      if (!data.messages.length) return;

      state.chatSessionId = data.sessionId || null;

      showStoredMessages(data.messages);

    } catch (e) {
      /* corrupted storage, ignore */
    }
  }

  function clearChat() {
    var timeline = $("#chat-timeline");
    /* Remove all non-welcome messages */
    var messages = timeline.querySelectorAll(".chat-message:not(.chat-welcome)");
    messages.forEach(function (msg) { msg.remove(); });

    /* Clear server-side session */
    if (state.chatSessionId) {
      fetch("/api/chat", {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: state.chatSessionId }),
      }).catch(function () { /* ignore */ });
    }

    var oldSessionId = state.chatSessionId;
    state.chatSessionId = null;
    localStorage.removeItem(userStorageKey());
    if (oldSessionId) {
      localStorage.removeItem(STORAGE_KEY + ":" + oldSessionId);
    }

    /* Show suggestions again */
    var suggestions = $("#a2ic-suggestions");
    if (suggestions) suggestions.style.display = "";

    showToast("Conversation vid\u00e9e", "success");
  }

  /* ===========================================
     Dark Mode
     =========================================== */

  function initTheme() {
    var saved = localStorage.getItem(THEME_KEY);
    if (saved) {
      document.documentElement.setAttribute("data-theme", saved);
    }
  }

  function toggleDarkMode() {
    var current = document.documentElement.getAttribute("data-theme");
    var next = current === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(THEME_KEY, next);
  }

  /* ===========================================
     Workflow Parameter Modal
     =========================================== */

  var _pendingWorkflow = null;

  function showParamModal(workflowName, pushToJira) {
    if (!state.workflowMeta) {
      /* Metadata not loaded yet -- fetch on-demand then retry */
      fetchWorkflowMeta().then(function () {
        showParamModal(workflowName, pushToJira);
      });
      return;
    }

    var meta = state.workflowMeta[workflowName];
    if (!meta || !meta.params || !meta.params.length) {
      /* No params, run directly */
      runWorkflow(workflowName, pushToJira);
      return;
    }

    _pendingWorkflow = { name: workflowName, pushToJira: pushToJira };

    var modal = $("#param-modal");
    var title = $("#param-modal-title");
    var form = $("#param-modal-form");

    title.textContent = "Param\u00e8tres : " + (meta.title || workflowName);

    var html = "";
    meta.params.forEach(function (p) {
      html += '<div class="modal-field">';
      html += '<label for="param-' + p.key + '">' + escapeHtml(p.label) + '</label>';
      if (p.type === "number") {
        html += '<input type="number" id="param-' + p.key + '" name="' + p.key + '"' +
          ' value="' + (p.default || "") + '"' +
          (p.min !== undefined ? ' min="' + p.min + '"' : '') +
          (p.max !== undefined ? ' max="' + p.max + '"' : '') +
          ' class="modal-input">';
      } else {
        html += '<input type="text" id="param-' + p.key + '" name="' + p.key + '"' +
          ' value="' + escapeHtml(String(p.default || "")) + '" class="modal-input">';
      }
      html += '</div>';
    });
    form.innerHTML = html;

    modal.hidden = false;
    /* Focus first input */
    var firstInput = form.querySelector("input");
    if (firstInput) firstInput.focus();
  }

  function hideParamModal() {
    var modal = $("#param-modal");
    if (modal) modal.hidden = true;
    _pendingWorkflow = null;
  }

  function submitParamModal() {
    if (!_pendingWorkflow) return;

    var form = $("#param-modal-form");
    var params = {};
    var inputs = form.querySelectorAll("input");
    inputs.forEach(function (input) {
      var val = input.value;
      if (input.type === "number") {
        val = parseInt(val, 10);
        if (isNaN(val)) val = parseInt(input.getAttribute("value"), 10);
      }
      params[input.name] = val;
    });

    var wf = _pendingWorkflow;
    /* Re-read toggle state at submit time (not at button click time) */
    var sideBtn = document.querySelector('.sidebar-btn[data-workflow="' + wf.name + '"]');
    var toggle = sideBtn ? sideBtn.querySelector(".jira-toggle") : null;
    var pushToJira = toggle ? toggle.checked : wf.pushToJira;

    hideParamModal();
    runWorkflow(wf.name, pushToJira, params);
    closeWorkflowsDrawer();
  }

  /* ===========================================
     Multi-Chat Panel
     =========================================== */

  var _fetchChatListTimer = null;
  function fetchChatList() {
    clearTimeout(_fetchChatListTimer);
    _fetchChatListTimer = setTimeout(function () {
    fetch("/api/chats")
      .then(function (r) { return r.json(); })
      .then(function (data) {
        state.chatList = data.chats || [];
        renderChatHistoryList();
      })
      .catch(function () {
        /* Fall back to local state */
        renderChatHistoryList();
      });
    }, 200);
  }

  function renderChatHistoryList() {
    var list = $("#a2ic-history-list");
    if (!list) return;

    if (!state.chatList.length) {
      list.innerHTML = '<div class="a2ic-history-empty">'
        + '<div class="a2ic-history-empty-icon-wrap"><span class="material-symbols-outlined">forum</span></div>'
        + '<p class="a2ic-history-empty-title">Pas encore de conversations</p>'
        + '<span class="a2ic-history-empty-hint">Posez une question ou lancez un workflow pour commencer.</span>'
        + '</div>';
      return;
    }

    /* Group chats by time */
    var now = new Date();
    var todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    var weekAgo = new Date(todayStart.getTime() - 7 * 24 * 60 * 60 * 1000);

    var today = [];
    var lastWeek = [];
    var older = [];

    state.chatList.forEach(function (chat) {
      var chatDate = new Date(chat.updated_at || chat.created_at || 0);
      if (chatDate >= todayStart) {
        today.push(chat);
      } else if (chatDate >= weekAgo) {
        lastWeek.push(chat);
      } else {
        older.push(chat);
      }
    });

    var html = "";

    function renderGroup(label, chats) {
      if (!chats.length) return "";
      var g = '<div class="a2ic-history-group-title">' + label + '</div>';
      chats.forEach(function (chat) {
        var isActive = chat.id === state.activeChatId;
        var icon = isActive ? "chat_bubble" : "history";
        g += '<div class="a2ic-history-item' + (isActive ? ' active' : '') + '" data-chat-id="' + escapeHtml(chat.id) + '">';
        g += '<span class="material-symbols-outlined">' + icon + '</span>';
        g += '<span class="a2ic-history-item-title">' + escapeHtml(chat.title || "Conversation") + '</span>';
        g += '<button class="a2ic-history-rename" data-rename-chat="' + escapeHtml(chat.id) + '" title="Renommer" aria-label="Renommer">';
        g += '<span class="material-symbols-outlined a2ic-icon-sm">edit</span>';
        g += '</button>';
        g += '<button class="a2ic-history-delete" data-delete-chat="' + escapeHtml(chat.id) + '" title="Supprimer" aria-label="Supprimer">';
        g += '<span class="material-symbols-outlined a2ic-icon-sm">delete</span>';
        g += '</button>';
        g += '</div>';
      });
      return g;
    }

    html += renderGroup("Aujourd'hui", today);
    html += renderGroup("7 derniers jours", lastWeek);
    html += renderGroup("Plus ancien", older);

    list.innerHTML = html;
  }

  function switchToChat(chatId) {
    var chat = state.chatList.find(function (c) { return c.id === chatId; });
    if (!chat) return;
    state.activeChatId = chatId;
    state.chatSessionId = chatId;

    /* Clear timeline */
    var timeline = $("#chat-timeline");
    var messages = timeline.querySelectorAll(".chat-message:not(.chat-welcome)");
    messages.forEach(function (msg) { msg.remove(); });

    /* This browser may have the full chat; otherwise the server has its text */
    var stored = null;
    try {
      stored = JSON.parse(localStorage.getItem(STORAGE_KEY + ":" + chatId));
    } catch (e) { /* ignore */ }
    if (stored && stored.messages && stored.messages.length) {
      showStoredMessages(stored.messages);
    } else {
      fetch("/api/chats/" + encodeURIComponent(chatId))
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (state.chatSessionId !== chatId) return;
          showStoredMessages((data.messages || []).map(function (m) {
            return m.role === "user"
              ? { type: "user", text: m.content }
              : { type: "ai", html: renderMarkdown(m.content), rawData: m.content };
          }));
        })
        .catch(function () { showToast("Impossible de charger la conversation.", "error"); });
    }

    renderChatHistoryList();
  }

  function startNewChat() {
    localStorage.removeItem(userStorageKey());
    state.chatSessionId = null;
    state.activeChatId = null;

    /* Clear timeline */
    var timeline = $("#chat-timeline");
    var messages = timeline.querySelectorAll(".chat-message:not(.chat-welcome)");
    messages.forEach(function (msg) { msg.remove(); });

    /* Show suggestions again */
    var suggestions = $("#a2ic-suggestions");
    if (suggestions) suggestions.style.display = "";

    /* Focus input */
    var input = $("#chat-input");
    if (input) input.focus();

    renderChatHistoryList();
  }

  function deleteChatById(chatId) {
    fetch("/api/chats/" + chatId, { method: "DELETE" })
      .then(function (r) { return r.json(); })
      .then(function () {
        state.chatList = state.chatList.filter(function (c) { return c.id !== chatId; });
        /* Remove from localStorage */
        try { localStorage.removeItem(STORAGE_KEY + ":" + chatId); } catch (e) { /* ignore */ }
        if (state.activeChatId === chatId) {
          startNewChat();
        }
        renderChatHistoryList();
        showToast("Conversation supprimee", "success");
      })
      .catch(function () {
        showToast("Erreur lors de la suppression", "error");
      });
  }

  function renameChatById(chatId, newTitle) {
    fetch("/api/chats/" + chatId, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: newTitle }),
    })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.success) {
          var chat = state.chatList.find(function (c) { return c.id === chatId; });
          if (chat) chat.title = data.title;
          renderChatHistoryList();
        }
      })
      .catch(function () {
        showToast("Impossible de renommer la conversation", "error");
        renderChatHistoryList();
      });
  }

  /* ===========================================
     Expert Mode (Segmented Control)
     =========================================== */

  function setExpertMode(mode) {
    if (!EXPERT_MODES[mode]) mode = "general";
    state.chatMode = mode;
    localStorage.setItem(CHAT_MODE_KEY, mode);

    /* Update segmented control buttons */
    $$(".a2ic-mode-btn").forEach(function (btn) {
      var isActive = btn.getAttribute("data-mode") === mode;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-pressed", isActive ? "true" : "false");
    });
  }

  /* ===========================================
     Model Selector
     =========================================== */

  /* The server sends the list, from src/config.py */
  var MODEL_OPTIONS = window.__A2IC_MODELS || {};

  function setModel(modelId) {
    /* A model saved in the browser may no longer exist */
    if (!MODEL_OPTIONS[modelId]) modelId = window.__A2IC_DEFAULT_MODEL;
    if (!MODEL_OPTIONS[modelId]) return;
    state.selectedModel = modelId;
    localStorage.setItem(MODEL_KEY, modelId);

    var label = $("#model-selector-label");
    if (label) label.textContent = MODEL_OPTIONS[modelId].label;

    /* Update menu active state */
    $$(".model-selector-option").forEach(function (opt) {
      opt.classList.toggle("active", opt.getAttribute("data-model") === modelId);
    });

    closeModelDropdown();
  }

  function toggleModelDropdown() {
    var dropdown = $("#model-selector-dropdown");
    if (!dropdown) return;
    var isOpen = dropdown.classList.contains("open");
    if (isOpen) {
      closeModelDropdown();
    } else {
      dropdown.classList.add("open");
      var trigger = $("#model-selector-trigger");
      if (trigger) trigger.setAttribute("aria-expanded", "true");
    }
  }

  function closeModelDropdown() {
    var dropdown = $("#model-selector-dropdown");
    if (!dropdown) return;
    dropdown.classList.remove("open");
    var trigger = $("#model-selector-trigger");
    if (trigger) trigger.setAttribute("aria-expanded", "false");
  }

  /* ===========================================
     Workflows Drawer
     =========================================== */

  function toggleWorkflowsDrawer() {
    var drawer = $("#a2ic-workflows-drawer");
    if (!drawer) return;
    state.workflowsDrawerOpen = !state.workflowsDrawerOpen;
    drawer.hidden = !state.workflowsDrawerOpen;
  }

  function closeWorkflowsDrawer() {
    var drawer = $("#a2ic-workflows-drawer");
    if (!drawer) return;
    state.workflowsDrawerOpen = false;
    drawer.hidden = true;
  }

  /* ===========================================
     Sidebar mobile toggle
     =========================================== */

  function toggleSidebar() {
    var sidebar = $("#sidebar");
    var overlay = $("#sidebar-overlay");
    sidebar.classList.toggle("open");
    overlay.classList.toggle("visible");
  }

  function closeSidebar() {
    var sidebar = $("#sidebar");
    var overlay = $("#sidebar-overlay");
    sidebar.classList.remove("open");
    overlay.classList.remove("visible");
  }

  /* ===========================================
     Toast
     =========================================== */

  function showToast(message, type) {
    var container = $("#toast-container");
    var toast = document.createElement("div");
    toast.className = "toast toast-" + (type || "success");
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(function () {
      toast.style.opacity = "0";
      toast.style.transition = "opacity " + (TOAST_FADE_MS / 1000) + "s ease";
      setTimeout(function () { toast.remove(); }, TOAST_FADE_MS);
    }, TOAST_DISPLAY_MS);
  }

  /* ===========================================
     Renderers (one per workflow)
     =========================================== */

  /* --- 1. Personas --- */
  function renderPersonas(data) {
    var personas = data.personas || [];
    var html = "";
    personas.forEach(function (p, i) {
      html += '<div class="persona-card">';
      html += '<h4>' + escapeHtml(p.name) + ' -- ' + escapeHtml(p.role) + '</h4>';
      html += '<div class="persona-meta">' +
        escapeHtml(p.location || "") + ' | ' +
        escapeHtml(p.device || "") + ' | Alphab\u00e9tisation : ' +
        escapeHtml(p.literacy_level || "?") +
        '</div>';
      if (p.quote_fr) {
        html += '<div class="persona-quote">"' + escapeHtml(p.quote_fr) + '"</div>';
      }
      html += '<div class="persona-section-label">Objectifs</div>';
      html += renderList(p.goals || []);
      html += '<div class="persona-section-label">Points de douleur</div>';
      html += renderList(p.pain_points || []);
      if (p.barriers && p.barriers.length) {
        html += '<div class="persona-section-label">Barri\u00e8res</div>';
        html += renderList(p.barriers);
      }
      html += '</div>';
    });
    return html;
  }

  /* --- 2. RICE Scoring --- */
  function renderRice(data) {
    var html = "";

    /* North Star */
    html += '<div class="north-star-panel">';
    html += '<h4>M\u00e9trique North Star</h4>';
    html += '<p><strong>' + escapeHtml(data.north_star_metric || "") + '</strong></p>';
    html += '<p>' + escapeHtml(data.north_star_description || "") + '</p>';
    html += '</div>';

    /* RICE Table */
    var features = data.features || [];
    var maxScore = 0;
    features.forEach(function (f) { if (f.rice_score > maxScore) maxScore = f.rice_score; });

    html += '<table class="rice-table">';
    html += '<thead><tr><th>#</th><th>Fonctionnalite</th><th>Portee</th><th>Impact</th><th>Confiance</th><th>Effort</th><th>Score RICE</th></tr></thead>';
    html += '<tbody>';
    features.forEach(function (f, i) {
      var barWidth = maxScore > 0 ? Math.max(4, (f.rice_score / maxScore) * 80) : 4;
      html += '<tr>';
      html += '<td>' + (i + 1) + '</td>';
      html += '<td>' + escapeHtml(f.name || "") +
        (f.rationale ? '<br><small>' + escapeHtml(f.rationale) + '</small>' : "") + '</td>';
      html += '<td>' + escapeHtml(f.reach || 0) + '</td>';
      html += '<td>' + escapeHtml(f.impact || 0) + '</td>';
      html += '<td>' + escapeHtml(f.confidence || 0) + '</td>';
      html += '<td>' + escapeHtml(f.effort || 0) + '</td>';
      html += '<td><span class="rice-bar" style="width:' + barWidth + 'px"></span>' + formatScore(f.rice_score) + '</td>';
      html += '</tr>';
    });
    html += '</tbody></table>';

    return html;
  }

  /* --- 3. User Stories --- */
  function renderStories(data) {
    var html = "";
    var epic = data.epic || {};
    var stories = data.stories || [];

    /* Epic */
    html += '<div class="story-epic">';
    html += '<h4>Epic : ' + escapeHtml(epic.summary || "") + '</h4>';
    html += '<p>' + escapeHtml(epic.description || "") + '</p>';
    html += '</div>';

    /* Stories */
    stories.forEach(function (s, i) {
      var acceptanceCriteria = s.acceptance_criteria || [];
      if (typeof acceptanceCriteria === "string") acceptanceCriteria = [acceptanceCriteria];

      html += '<div class="story-card">';
      html += '<h4>R\u00e9cit ' + (i + 1) + ' : ' + escapeHtml(s.summary || "") + '</h4>';
      html += '<div class="story-user-story">' + escapeHtml(s.user_story || "") + '</div>';
      html += '<div class="story-ac-label">Crit\u00e8res d\'acceptation</div>';
      html += '<ul class="story-ac-list">';
      acceptanceCriteria.forEach(function (c) {
        html += '<li>' + escapeHtml(c) + '</li>';
      });
      html += '</ul>';
      html += '<div class="story-meta">';
      html += '<span>Points : <strong>' + escapeHtml(s.story_points || "?") + '</strong></span>';
      html += '<span>Priorit\u00e9 : <strong>' + escapeHtml(s.priority || "?") + '</strong></span>';
      html += '</div>';
      html += '</div>';
    });

    return html;
  }

  /* --- 4. Backlog Review --- */
  function renderBacklogReview(data) {
    var html = "";
    var score = Number(data.health_score) || 0;
    var scoreClass = score >= 7 ? "health-good" : (score >= 4 ? "health-medium" : "health-poor");

    /* Health gauge */
    html += '<div class="health-gauge">';
    html += '<div class="health-score ' + scoreClass + '">' + score + '/10</div>';
    html += '<div class="health-label">' + escapeHtml(data.health_label || "") + '</div>';
    html += '<div class="health-summary">' + escapeHtml(data.summary || "") + '</div>';
    html += '</div>';

    /* Strengths */
    var strengths = data.strengths || [];
    if (strengths.length) {
      html += '<div class="review-panel">';
      html += '<h4>Points forts</h4>';
      html += '<ul>';
      strengths.forEach(function (s) { html += '<li>' + escapeHtml(s) + '</li>'; });
      html += '</ul></div>';
    }

    /* Improvements */
    var improvements = data.improvements || [];
    if (improvements.length) {
      html += '<div class="review-panel">';
      html += '<h4>Am\u00e9liorations recommand\u00e9es</h4>';
      improvements.forEach(function (imp) {
        var pKey = String(imp.priority || "").toLowerCase();
        var pClass = /^(haute|high)$/.test(pKey) ? "high"
          : /^(moyenne|medium)$/.test(pKey) ? "medium"
          : /^(basse|low)$/.test(pKey) ? "low" : "";
        html += '<div class="improvement-row">';
        html += '<div><strong>' + escapeHtml(imp.issue || "") + '</strong><br>' + escapeHtml(imp.recommendation || "") + '</div>';
        html += '<span class="priority-badge ' + pClass + '">' + escapeHtml(imp.priority || "") + '</span>';
        html += '</div>';
      });
      html += '</div>';
    }

    /* Missing stories */
    var missing = data.missing_stories || [];
    if (missing.length) {
      html += '<div class="review-panel"><h4>Stories manquantes</h4><ul>';
      missing.forEach(function (m) {
        html += '<li><strong>' + escapeHtml(m.summary || "") + '</strong> : ' + escapeHtml(m.rationale || "") + '</li>';
      });
      html += '</ul></div>';
    }

    /* Sprint recommendation */
    var sprint = data.sprint_recommendation || {};
    if (sprint.sprint_goal) {
      html += '<div class="review-panel">';
      html += '<h4>Recommandation de sprint</h4>';
      html += '<p><strong>Objectif :</strong> ' + escapeHtml(sprint.sprint_goal) + '</p>';
      if (sprint.suggested_issues && sprint.suggested_issues.length) {
        html += '<p><strong>Issues suggerees :</strong> ' + escapeHtml(sprint.suggested_issues.join(", ")) + '</p>';
      }
      if (sprint.capacity_warning) {
        html += '<p class="a2ic-capacity-warning">' + escapeHtml(sprint.capacity_warning) + '</p>';
      }
      html += '</div>';
    }

    return html;
  }

  /* --- 5. Release Notes --- */
  function renderReleaseNotes(data) {
    var notes = data.notes || {};
    var version = data.version || "";
    var tabs = [
      { key: "agriculteurs", label: "Agriculteurs" },
      { key: "stakeholders", label: "Parties prenantes" },
      { key: "support", label: "Support" },
    ];

    var html = '<div class="tab-container">';

    /* Tab nav */
    html += '<div class="tab-nav">';
    tabs.forEach(function (tab, i) {
      html += '<button class="tab-btn' + (i === 0 ? " active" : "") + '" data-tab="' + tab.key + '">' + escapeHtml(tab.label) + '</button>';
    });
    html += '</div>';

    /* Tab panels */
    tabs.forEach(function (tab, i) {
      var section = notes[tab.key] || {};
      html += '<div class="tab-panel' + (i === 0 ? " active" : "") + '" data-tab="' + tab.key + '">';
      html += '<h4>' + escapeHtml(section.title || tab.label) + ' -- v' + escapeHtml(String(version).replace(/^v/, "")) + '</h4>';
      html += '<div class="tab-intro">' + escapeHtml(section.intro || "") + '</div>';

      /* Changes */
      var changes = section.changes || [];
      if (changes.length) {
        html += '<ul>';
        changes.forEach(function (c) { html += '<li>' + escapeHtml(c) + '</li>'; });
        html += '</ul>';
      }

      /* Stakeholder extras */
      if (tab.key === "stakeholders") {
        if (section.business_impact) {
          html += '<div class="sub-section"><h5>Impact business</h5><p>' + escapeHtml(section.business_impact) + '</p></div>';
        }
        if (section.kpis_impacted && section.kpis_impacted.length) {
          html += '<div class="sub-section"><h5>KPIs impactes</h5>';
          html += '<ul>';
          section.kpis_impacted.forEach(function (k) { html += '<li>' + escapeHtml(k) + '</li>'; });
          html += '</ul></div>';
        }
      }

      /* Support extras */
      if (tab.key === "support") {
        if (section.breaking_changes && section.breaking_changes.length) {
          html += '<div class="sub-section"><h5>Changements incompatibles</h5>';
          html += '<ul>';
          section.breaking_changes.forEach(function (b) { html += '<li>' + escapeHtml(b) + '</li>'; });
          html += '</ul></div>';
        }
        if (section.known_issues && section.known_issues.length) {
          html += '<div class="sub-section"><h5>Probl\u00e8mes connus</h5>';
          html += '<ul>';
          section.known_issues.forEach(function (k) { html += '<li>' + escapeHtml(k) + '</li>'; });
          html += '</ul></div>';
        }
      }

      html += '</div>';
    });

    html += '</div>';
    return html;
  }

  /* --- 6. Retro --- */
  function renderRetro(data) {
    var html = "";

    /* Icebreaker */
    var ice = data.icebreaker || {};
    html += '<div class="retro-icebreaker">';
    html += '<h4>Brise-glace</h4>';
    html += '<p><strong>' + escapeHtml(ice.question || "") + '</strong></p>';
    html += '<p>' + escapeHtml(ice.context || "") + '</p>';
    html += '</div>';

    /* 4L Grid */
    var sections = [
      { key: "liked", label: "Appr\u00e9ci\u00e9", cssClass: "liked" },
      { key: "learned", label: "Appris", cssClass: "learned" },
      { key: "lacked", label: "Manqu\u00e9", cssClass: "lacked" },
      { key: "longed_for", label: "Aspir\u00e9", cssClass: "longed-for" },
    ];

    html += '<div class="retro-grid">';
    sections.forEach(function (sec) {
      var items = data[sec.key] || [];
      html += '<div class="retro-section ' + sec.cssClass + '">';
      html += '<h4>' + sec.label + ' (' + items.length + ')</h4>';
      items.forEach(function (item) {
        html += '<div class="retro-item">';
        html += '<strong>' + escapeHtml(item.item || "") + '</strong>';
        html += '<span>' + escapeHtml(item.detail || "") + '</span>';
        html += ' <em>-- ' + escapeHtml(item.who || "") + '</em>';
        html += '</div>';
      });
      html += '</div>';
    });
    html += '</div>';

    /* Discussion topics */
    var topics = data.discussion_topics || [];
    if (topics.length) {
      html += '<table class="retro-table">';
      html += '<caption>Sujets de discussion</caption>';
      html += '<thead><tr><th>Sujet</th><th>Temps (min)</th></tr></thead>';
      html += '<tbody>';
      topics.forEach(function (t) {
        html += '<tr><td>' + escapeHtml(t.topic || "") + '</td><td>' + escapeHtml(t.time_minutes || "") + '</td></tr>';
      });
      html += '</tbody></table>';
    }

    /* Action items */
    var actions = data.action_items || [];
    if (actions.length) {
      html += '<table class="retro-table">';
      html += '<caption>Actions</caption>';
      html += '<thead><tr><th>Action</th><th>Responsable</th><th>\u00c9ch\u00e9ance</th></tr></thead>';
      html += '<tbody>';
      actions.forEach(function (a) {
        html += '<tr>';
        html += '<td>' + escapeHtml(a.action || "") + '</td>';
        html += '<td>' + escapeHtml(a.owner || "") + '</td>';
        html += '<td>' + escapeHtml(a.deadline || "") + '</td>';
        html += '</tr>';
      });
      html += '</tbody></table>';
    }

    return html;
  }

  /* ===========================================
     Helpers
     =========================================== */

  function escapeHtml(str) {
    var div = document.createElement("div");
    div.appendChild(document.createTextNode(str));
    /* Quotes too, because the result is also used inside attributes */
    return div.innerHTML.replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function renderList(items) {
    var html = '<ul class="persona-list">';
    items.forEach(function (item) {
      html += '<li>' + escapeHtml(item) + '</li>';
    });
    html += '</ul>';
    return html;
  }

  function formatScore(score) {
    return typeof score === "number" ? formatNumber(score) : "?";
  }

  function formatNumber(n) {
    return Math.round(n).toLocaleString("fr-FR");
  }

  /* ===========================================
     Regenerate last message
     =========================================== */

  function regenerateLastMessage() {
    if (state.isRunning) return;

    var timeline = $("#chat-timeline");
    /* Find the last user message */
    var userMessages = timeline.querySelectorAll(".chat-message-user");
    if (!userMessages.length) return;

    var lastUserMsg = userMessages[userMessages.length - 1];
    if (lastUserMsg._isWorkflow) {
      showToast("Relancez le workflow depuis le menu.", "error");
      return;
    }
    var p = lastUserMsg.querySelector("p");
    var text = p ? p.textContent : "";
    if (!text.trim()) return;

    /* Asking again after a write would offer the same items a second time */
    var answer = lastUserMsg.nextElementSibling;
    while (answer) {
      if (answer.querySelector(".jira-decided")) {
        showToast("Une proposition de cette r\u00e9ponse a d\u00e9j\u00e0 \u00e9t\u00e9 envoy\u00e9e \u00e0 Jira. Posez une nouvelle question.", "error");
        return;
      }
      answer = answer.nextElementSibling;
    }

    /* Remove last AI message(s) after the last user message */
    var sibling = lastUserMsg.nextElementSibling;
    while (sibling) {
      var next = sibling.nextElementSibling;
      if (sibling.classList.contains("chat-message-ai")) {
        sibling.remove();
      }
      sibling = next;
    }

    /* Re-send the message */
    lastUserMsg.remove();
    sendFreeMessage(text.trim(), true);
  }

  /* ===========================================
     Usage Badge
     =========================================== */

  function updateUsageBadge(usage) {
    var badge = $("#usage-badge");
    if (!badge || !usage) return;
    badge.textContent = usage.used + "/" + usage.limit;
    badge.classList.toggle("usage-low", usage.remaining <= 3 && usage.remaining > 0);
    badge.classList.toggle("usage-empty", usage.remaining === 0);
  }

  function fetchUsage() {
    fetch("/api/usage")
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.success && data.usage) {
          updateUsageBadge(data.usage);
        }
      })
      .catch(function () { /* silent */ });
  }

  /* ===========================================
     Info Modal (Help / About / Privacy / Terms)
     =========================================== */

  function openInfoModal(key) {
    var content = INFO_MODAL_CONTENT[key];
    if (!content) return;
    var overlay = $("#info-modal");
    var titleEl = $("#info-modal-title");
    var bodyEl = $("#info-modal-body");
    if (!overlay || !titleEl || !bodyEl) return;
    titleEl.textContent = content.title;
    bodyEl.innerHTML = sanitizeHtml(content.body);
    overlay.hidden = false;
  }

  function closeInfoModal() {
    var overlay = $("#info-modal");
    if (overlay) overlay.hidden = true;
  }

  /* ===========================================
     Event Binding
     =========================================== */

  document.addEventListener("DOMContentLoaded", function () {
    /* Theme init */
    initTheme();

    /* Restore persisted chat */
    restoreChatFromStorage();

    /* Status check on load + every 60s */
    checkStatus();
    var _statusInterval = setInterval(checkStatus, STATUS_CHECK_INTERVAL_MS);
    window.addEventListener("beforeunload", function () {
      clearInterval(_statusInterval);
      clearTimeout(_fetchChatListTimer);
    });

    /* Fetch workflow metadata (for params) */
    fetchWorkflowMeta();

    /* Fetch chat list */
    fetchChatList();

    /* Fetch usage stats */
    fetchUsage();

    /* Prevent toggle clicks from triggering parent workflow button */
    $$(".jira-mini-toggle").forEach(function (label) {
      label.addEventListener("click", function (e) { e.stopPropagation(); });
    });

    /* Guest role: disable Jira toggles */
    if (window.userRole === "guest") {
      $$(".jira-mini-toggle").forEach(function (label) {
        var checkbox = label.querySelector(".jira-toggle");
        if (checkbox) {
          checkbox.checked = false;
          checkbox.disabled = true;
        }
        label.classList.add("is-disabled");
        label.title = "R\u00e9serv\u00e9 aux utilisateurs authentifi\u00e9s";
      });
    }

    /* Sidebar workflow buttons -- show param modal */
    $$(".sidebar-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var name = btn.getAttribute("data-workflow");
        var toggle = btn.querySelector(".jira-toggle");
        var pushToJira = toggle ? toggle.checked : false;
        showParamModal(name, pushToJira);
        closeSidebar();
      });
    });

    /* Run all button */
    var runAllBtn = $("#btn-run-all");
    if (runAllBtn) {
      runAllBtn.addEventListener("click", function () {
        runAll();
        closeWorkflowsDrawer();
        closeSidebar();
      });
    }

    /* Dark mode toggle */
    var darkModeBtn = $("#btn-dark-mode");
    if (darkModeBtn) {
      darkModeBtn.addEventListener("click", toggleDarkMode);
    }

    /* --- Expert mode (segmented control) --- */
    setExpertMode(state.chatMode);

    $$(".a2ic-mode-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        setExpertMode(btn.getAttribute("data-mode"));
      });
    });

    /* --- Model selector --- */
    setModel(state.selectedModel);

    var modelTrigger = $("#model-selector-trigger");
    if (modelTrigger) {
      modelTrigger.addEventListener("click", function (e) {
        e.stopPropagation();
        toggleModelDropdown();
      });
    }

    $$(".model-selector-option").forEach(function (opt) {
      opt.addEventListener("click", function (e) {
        e.stopPropagation();
        setModel(opt.getAttribute("data-model"));
      });
    });

    /* Close dropdowns when clicking outside */
    document.addEventListener("click", function (e) {
      var modelDropdown = $("#model-selector-dropdown");
      if (modelDropdown && !modelDropdown.contains(e.target)) {
        closeModelDropdown();
      }
    });

    /* Close dropdowns on Escape key */
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        closeModelDropdown();
      }
    });

    /* --- New Chat button --- */
    var newChatBtn = $("#btn-new-chat");
    if (newChatBtn) {
      newChatBtn.addEventListener("click", startNewChat);
    }

    /* Chat history clicks (event delegation) */
    var chatHistoryList = $("#a2ic-history-list");
    if (chatHistoryList) {
      chatHistoryList.addEventListener("click", function (e) {
        /* Rename button */
        var renameBtn = e.target.closest("[data-rename-chat]");
        if (renameBtn) {
          e.stopPropagation();
          var chatId = renameBtn.getAttribute("data-rename-chat");
          var item = renameBtn.closest(".a2ic-history-item");
          var titleSpan = item && item.querySelector(".a2ic-history-item-title");
          if (!titleSpan) return;
          var current = titleSpan.textContent;
          var input = document.createElement("input");
          input.type = "text";
          input.value = current;
          input.className = "a2ic-history-inline-input";
          titleSpan.replaceWith(input);
          input.focus();
          input.select();
          function commitRename() {
            var val = input.value.trim();
            if (val && val !== current) renameChatById(chatId, val);
            else renderChatHistoryList();
          }
          input.addEventListener("keydown", function (ev) {
            if (ev.key === "Enter") { ev.preventDefault(); commitRename(); }
            if (ev.key === "Escape") { renderChatHistoryList(); }
          });
          input.addEventListener("blur", commitRename);
          return;
        }
        /* Delete button */
        var deleteBtn = e.target.closest("[data-delete-chat]");
        if (deleteBtn) {
          e.stopPropagation();
          deleteChatById(deleteBtn.getAttribute("data-delete-chat"));
          return;
        }
        /* Chat item click */
        var item = e.target.closest(".a2ic-history-item");
        if (item) {
          switchToChat(item.getAttribute("data-chat-id"));
        }
      });
    }

    /* --- Workflows drawer toggle via "+" attach button --- */
    var attachBtn = $("#btn-attach");
    if (attachBtn) {
      attachBtn.addEventListener("click", function () {
        toggleWorkflowsDrawer();
      });
    }

    /* Close drawer button */
    var closeDrawerBtn = $("#btn-close-drawer");
    if (closeDrawerBtn) {
      closeDrawerBtn.addEventListener("click", closeWorkflowsDrawer);
    }

    /* --- Suggestion pills --- */
    $$(".a2ic-suggestion-pill").forEach(function (pill) {
      pill.addEventListener("click", function () {
        var suggestion = pill.getAttribute("data-suggestion");
        if (suggestion) {
          /* Decode HTML entities */
          var temp = document.createElement("div");
          temp.innerHTML = suggestion;
          var text = temp.textContent || temp.innerText;
          if (text.trim() && !state.isRunning) {
            sendFreeMessage(text.trim());
          }
        }
      });
    });

    /* Sidebar mobile toggle */
    var sidebarToggle = $("#sidebar-toggle");
    if (sidebarToggle) {
      sidebarToggle.addEventListener("click", toggleSidebar);
    }

    /* Sidebar overlay close */
    var overlay = $("#sidebar-overlay");
    if (overlay) {
      overlay.addEventListener("click", closeSidebar);
    }

    /* Copy + Export + Actions buttons (event delegation) */
    document.addEventListener("click", function (e) {
      if (e.target.classList.contains("btn-copy") || e.target.closest(".btn-copy")) {
        copyBubbleContent(e.target.closest(".btn-copy") || e.target);
      } else if (e.target.classList.contains("btn-export")) {
        var bubble = e.target.closest(".chat-message");
        var format = e.target.getAttribute("data-format");
        if (format === "json") exportAsJson(bubble);
        else if (format === "md") exportAsMarkdown(bubble);
      } else if (e.target.closest(".a2ic-thumbs-btn")) {
        var thumbsBtn = e.target.closest(".a2ic-thumbs-btn");
        thumbsBtn.innerHTML = '<span class="material-symbols-outlined">thumb_up</span>';
        thumbsBtn.classList.add("active");
        thumbsBtn.disabled = true;
      } else if (e.target.closest(".jira-proposal-confirm")) {
        confirmProposal(e.target.closest(".jira-proposal-confirm"));
      } else if (e.target.closest(".jira-proposal-ignore")) {
        closeProposal(e.target.closest(".jira-proposal"), "Proposition ignor\u00e9e. Rien n'a \u00e9t\u00e9 \u00e9crit dans Jira.", "info");
      } else if (e.target.closest(".a2ic-regenerate-btn")) {
        regenerateLastMessage();
      }
    });

    /* Parameter modal events */
    var paramModalClose = $("#param-modal-close");
    var paramModalCancel = $("#param-modal-cancel");
    var paramModalForm = $("#param-modal-form");
    var paramModal = $("#param-modal");

    if (paramModalClose) paramModalClose.addEventListener("click", hideParamModal);
    if (paramModalCancel) paramModalCancel.addEventListener("click", hideParamModal);
    if (paramModalForm) {
      paramModalForm.addEventListener("submit", function (e) {
        e.preventDefault();
        submitParamModal();
      });
    }
    if (paramModal) {
      paramModal.addEventListener("click", function (e) {
        if (e.target === paramModal) hideParamModal();
      });
    }

    /* --- Info modal (Help / About / Privacy / Terms) --- */
    document.addEventListener("click", function (e) {
      var trigger = e.target.closest("[data-info-modal]");
      if (trigger) {
        e.preventDefault();
        e.stopPropagation();
        openInfoModal(trigger.getAttribute("data-info-modal"));
      }
    });

    var infoModalOverlay = $("#info-modal");
    var infoModalClose = $("#info-modal-close");
    if (infoModalClose) infoModalClose.addEventListener("click", closeInfoModal);
    if (infoModalOverlay) {
      infoModalOverlay.addEventListener("click", function (e) {
        if (e.target === infoModalOverlay) closeInfoModal();
      });
    }
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && infoModalOverlay && !infoModalOverlay.hidden) {
        closeInfoModal();
      }
    });

    /* Chat input -- auto-resize, Enter to send, enable/disable button */
    var chatInput = $("#chat-input");
    var sendBtn = $("#btn-send");

    if (chatInput && sendBtn) {
      /* Auto-resize textarea */
      chatInput.addEventListener("input", function () {
        chatInput.style.height = "auto";
        chatInput.style.height = Math.min(chatInput.scrollHeight, CHAT_INPUT_MAX_HEIGHT_PX) + "px";
        sendBtn.disabled = !chatInput.value.trim();
      });

      /* Enter to send, Shift+Enter for newline */
      chatInput.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          if (chatInput.value.trim() && !state.isRunning) {
            var text = chatInput.value;
            chatInput.value = "";
            chatInput.style.height = "auto";
            sendBtn.disabled = true;
            sendFreeMessage(text);
          }
        }
      });

      /* Send button click */
      sendBtn.addEventListener("click", function () {
        if (chatInput.value.trim() && !state.isRunning) {
          var text = chatInput.value;
          chatInput.value = "";
          chatInput.style.height = "auto";
          sendBtn.disabled = true;
          sendFreeMessage(text);
        }
      });
    }

    /* Tab switching (event delegation) */
    document.addEventListener("click", function (e) {
      if (!e.target.classList.contains("tab-btn")) return;
      var tabKey = e.target.getAttribute("data-tab");
      var container = e.target.closest(".tab-container");
      if (!container) return;

      /* Update buttons */
      container.querySelectorAll(".tab-btn").forEach(function (btn) {
        btn.classList.toggle("active", btn.getAttribute("data-tab") === tabKey);
      });

      /* Update panels */
      container.querySelectorAll(".tab-panel").forEach(function (panel) {
        panel.classList.toggle("active", panel.getAttribute("data-tab") === tabKey);
      });
    });

  });

})();
