const state = {
  token: localStorage.getItem("folioqa_token") || "",
  user: null,
  sessions: [],
  activeSessionId: null,
  mode: "chatbot",
  documents: [],
  messages: [],
  quizQuestions: [],
  answeredMap: {},
  authMode: "login",
};

const els = {
  authView: document.getElementById("auth-view"),
  appView: document.getElementById("app-view"),
  tabLogin: document.getElementById("tab-login"),
  tabRegister: document.getElementById("tab-register"),
  authForm: document.getElementById("auth-form"),
  usernameGroup: document.getElementById("username-group"),
  authUsername: document.getElementById("auth-username"),
  authEmail: document.getElementById("auth-email"),
  authPassword: document.getElementById("auth-password"),
  authError: document.getElementById("auth-error"),
  authSubmit: document.getElementById("auth-submit"),

  userBadge: document.getElementById("user-badge"),
  logoutBtn: document.getElementById("logout-btn"),
  newSessionBtn: document.getElementById("new-session-btn"),
  sessionList: document.getElementById("session-list"),
  activeSessionTitle: document.getElementById("active-session-title"),
  modeChatbot: document.getElementById("mode-chatbot"),
  modeQa: document.getElementById("mode-qa"),
  pdfInput: document.getElementById("pdf-input"),
  openQuizBtn: document.getElementById("open-quiz-btn"),
  docList: document.getElementById("doc-list"),

  chatPane: document.getElementById("chat-pane"),
  messagesContainer: document.getElementById("messages-container"),
  chatForm: document.getElementById("chat-form"),
  chatInput: document.getElementById("chat-input"),
  sendBtn: document.getElementById("send-btn"),

  quizPane: document.getElementById("quiz-pane"),
  quizDocSummary: document.getElementById("quiz-doc-summary"),
  closeQuizBtn: document.getElementById("close-quiz-btn"),
  quizConfigForm: document.getElementById("quiz-config-form"),
  quizTopic: document.getElementById("quiz-topic"),
  quizCount: document.getElementById("quiz-count"),
  generateQuizSubmit: document.getElementById("generate-quiz-submit"),
  quizStatus: document.getElementById("quiz-status"),
  quizQuestions: document.getElementById("quiz-questions"),
  quizScore: document.getElementById("quiz-score"),
};

function showAuthScreen() {
  if (els.appView) els.appView.classList.add("hidden");
  if (els.authView) els.authView.classList.remove("hidden");
}

function showAppScreen() {
  if (els.authView) els.authView.classList.add("hidden");
  if (els.appView) els.appView.classList.remove("hidden");
}

async function apiFetch(path, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  if (state.token) {
    headers.Authorization = "Bearer " + state.token;
  }
  if (
    !(options.body instanceof FormData) &&
    !headers["Content-Type"] &&
    options.body
  ) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(
    path,
    Object.assign({}, options, { headers: headers }),
  );
  const data = await response.json().catch(function () {
    return {};
  });

  if (!response.ok) {
    if (
      response.status === 401 &&
      path !== "/api/auth/login" &&
      path !== "/api/auth/register"
    ) {
      logout();
    }
    throw new Error(data.detail || "Request failed (" + response.status + ")");
  }
  return data;
}

function showAuthError(message) {
  if (!els.authError) return;
  els.authError.textContent = message;
  els.authError.classList.remove("hidden");
}

function clearAuthError() {
  if (!els.authError) return;
  els.authError.textContent = "";
  els.authError.classList.add("hidden");
}

function setAuthTab(mode) {
  state.authMode = mode;
  clearAuthError();
  const isRegister = mode === "register";

  if (els.tabLogin) {
    els.tabLogin.classList.toggle("active", !isRegister);
    els.tabLogin.setAttribute("aria-selected", String(!isRegister));
  }
  if (els.tabRegister) {
    els.tabRegister.classList.toggle("active", isRegister);
    els.tabRegister.setAttribute("aria-selected", String(isRegister));
  }
  if (els.usernameGroup) {
    els.usernameGroup.classList.toggle("hidden", !isRegister);
  }
  if (els.authUsername) {
    els.authUsername.required = isRegister;
  }
  if (els.authSubmit) {
    els.authSubmit.textContent = isRegister ? "Create Account" : "Sign In";
  }

  if (isRegister && els.authUsername) {
    els.authUsername.focus();
  } else if (els.authEmail) {
    els.authEmail.focus();
  }
}

function logout() {
  state.token = "";
  state.user = null;
  state.sessions = [];
  state.activeSessionId = null;
  state.documents = [];
  state.messages = [];
  localStorage.removeItem("folioqa_token");
  showAuthScreen();
}

async function handleAuthSubmit(event) {
  event.preventDefault();
  clearAuthError();

  const email = ((els.authEmail && els.authEmail.value) || "").trim();
  const password = (els.authPassword && els.authPassword.value) || "";
  const username = ((els.authUsername && els.authUsername.value) || "").trim();

  if (!email) {
    showAuthError("Please enter your email address.");
    if (els.authEmail) els.authEmail.focus();
    return;
  }

  if (state.authMode === "register" && !username) {
    showAuthError("Please enter a username to create an account.");
    if (els.authUsername) els.authUsername.focus();
    return;
  }

  if (password.length < 6) {
    showAuthError("Password must be at least 6 characters.");
    if (els.authPassword) els.authPassword.focus();
    return;
  }

  if (els.authSubmit) els.authSubmit.disabled = true;

  try {
    const endpoint =
      state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
    const payload =
      state.authMode === "register"
        ? { username: username, email: email, password: password }
        : { email: email, password: password };

    const data = await apiFetch(endpoint, {
      method: "POST",
      body: JSON.stringify(payload),
    });

    state.token = data.access_token;
    state.user = data.user;
    localStorage.setItem("folioqa_token", state.token);
    await enterApp();
  } catch (err) {
    const msg =
      err.message === "Failed to fetch"
        ? "Cannot reach backend server. Make sure Uvicorn is running on port 8000."
        : err.message;
    showAuthError(msg);
  } finally {
    if (els.authSubmit) els.authSubmit.disabled = false;
  }
}

async function enterApp() {
  if (!state.user) {
    state.user = await apiFetch("/api/auth/me");
  }
  showAppScreen();
  if (els.userBadge) {
    els.userBadge.textContent = state.user.username || "Shashank K";
  }

  await loadSessions();
  if (!state.activeSessionId && state.sessions.length > 0) {
    await selectSession(state.sessions[0].id);
  } else if (!state.activeSessionId) {
    await createNewSession("New Chat");
  }
}

async function loadSessions() {
  state.sessions = await apiFetch("/api/sessions");
  renderSessionList();
}

function renderSessionList() {
  if (!els.sessionList) return;
  els.sessionList.innerHTML = "";

  for (const s of state.sessions) {
    const li = document.createElement("li");
    li.className =
      s.id === state.activeSessionId ? "session-item active" : "session-item";

    const titleSpan = document.createElement("span");
    titleSpan.className = "session-title-text";
    titleSpan.textContent = s.title;

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "session-delete-btn";
    delBtn.title = "Delete " + s.title;
    delBtn.setAttribute("aria-label", "Delete " + s.title);
    delBtn.textContent = "Delete";

    delBtn.addEventListener("click", function (event) {
      event.stopPropagation();
      deleteSessionById(s.id);
    });

    li.appendChild(titleSpan);
    li.appendChild(delBtn);
    li.addEventListener("click", function () {
      selectSession(s.id);
    });
    els.sessionList.appendChild(li);
  }
}

async function createNewSession(defaultTitle) {
  const rawPrompt =
    typeof defaultTitle === "string"
      ? defaultTitle
      : window.prompt("Chat name:", "New Chat");
  if (defaultTitle === undefined && rawPrompt === null) return;
  const title = (rawPrompt || "New Chat").trim() || "New Chat";

  const created = await apiFetch("/api/sessions", {
    method: "POST",
    body: JSON.stringify({ title: title, mode: state.mode || "chatbot" }),
  });
  state.sessions.unshift(created);
  renderSessionList();
  await selectSession(created.id);
  if (els.chatInput) els.chatInput.focus();
}

async function selectSession(sessionId) {
  state.activeSessionId = sessionId;
  const sessionObj = state.sessions.find(function (s) {
    return s.id === sessionId;
  });
  if (sessionObj) {
    if (els.activeSessionTitle)
      els.activeSessionTitle.textContent = sessionObj.title;
    setMode(sessionObj.mode || "chatbot", false);
  }
  renderSessionList();
  resetQuizView();
  showChatPane();

  const results = await Promise.all([
    apiFetch("/api/documents/" + sessionId),
    apiFetch("/api/sessions/" + sessionId + "/messages"),
  ]);
  state.documents = results[0];
  state.messages = results[1];
  renderDocuments();
  renderMessages();
}

async function deleteSessionById(sessionId) {
  await apiFetch("/api/sessions/" + sessionId, { method: "DELETE" });
  if (state.activeSessionId === sessionId) {
    state.activeSessionId = null;
  }
  await loadSessions();

  if (state.sessions.length > 0) {
    await selectSession(state.activeSessionId || state.sessions[0].id);
  } else {
    if (els.activeSessionTitle)
      els.activeSessionTitle.textContent = "Select or create a chat";
    state.documents = [];
    state.messages = [];
    renderDocuments();
    renderMessages();
  }
}

function setMode(newMode, persist) {
  const shouldPersist = persist !== false;
  state.mode = newMode;
  if (els.modeChatbot)
    els.modeChatbot.classList.toggle("active", newMode === "chatbot");
  if (els.modeQa) els.modeQa.classList.toggle("active", newMode === "qa");

  if (shouldPersist && state.activeSessionId) {
    apiFetch("/api/sessions/" + state.activeSessionId, {
      method: "PATCH",
      body: JSON.stringify({ mode: newMode }),
    })
      .then(function (updated) {
        const idx = state.sessions.findIndex(function (s) {
          return s.id === updated.id;
        });
        if (idx !== -1) state.sessions[idx] = updated;
        renderSessionList();
      })
      .catch(function () {});
  }
}

function renderDocuments() {
  if (!els.docList) return;
  els.docList.innerHTML = "";
  if (!state.documents.length) {
    els.docList.textContent = "None uploaded yet";
    if (els.quizDocSummary)
      els.quizDocSummary.textContent = "No PDF uploaded in this session yet.";
    return;
  }

  for (const doc of state.documents) {
    const chip = document.createElement("span");
    chip.className = "doc-chip";
    chip.textContent = doc.doc_name + " (" + doc.page_count + "p)";
    els.docList.appendChild(chip);
  }

  const names = state.documents
    .map(function (d) {
      return d.doc_name + " (" + d.page_count + "p)";
    })
    .join(", ");
  if (els.quizDocSummary)
    els.quizDocSummary.textContent = "Loaded documents: " + names;
}

async function handlePdfUpload(event) {
  const files = event.target && event.target.files;
  const file = files && files[0];
  if (event.target) event.target.value = "";
  if (!file || !state.activeSessionId) return;

  const formData = new FormData();
  formData.append("session_id", state.activeSessionId);
  formData.append("file", file);

  if (els.docList) els.docList.textContent = "Uploading " + file.name + "...";
  try {
    const uploaded = await apiFetch("/api/documents/upload", {
      method: "POST",
      body: formData,
    });
    state.documents.unshift(uploaded);
    renderDocuments();
    setMode("qa", true);
  } catch (err) {
    renderDocuments();
    if (els.docList) {
      const errSpan = document.createElement("span");
      errSpan.className = "error-text";
      errSpan.textContent = "Upload failed: " + err.message;
      els.docList.appendChild(errSpan);
    }
  }
}

function formatInlineMarkdown(text) {
  let html = escapeHtml(text);
  html = html.replace(/`([^`\n]+)`/g, "<code>$1</code>");
  html = html.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");
  return html;
}

function renderMarkdown(rawText) {
  const normalized = String(rawText == null ? "" : rawText)
    .replace(/\r\n/g, "\n")
    .trim();
  if (!normalized) return "";

  const codeBlocks = [];
  const withPlaceholders = normalized.replace(
    /```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g,
    function (_match, _lang, codeBody) {
      const idx = codeBlocks.length;
      codeBlocks.push(
        "<pre><code>" + escapeHtml(codeBody.trimEnd()) + "</code></pre>",
      );
      return "@@CODEBLOCK_" + idx + "@@";
    },
  );

  const lines = withPlaceholders.split("\n");
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i].trim();

    if (!line || /^-{3,}$/.test(line)) {
      i += 1;
      continue;
    }

    const codeMatch = line.match(/^@@CODEBLOCK_(\d+)@@$/);
    if (codeMatch) {
      blocks.push(codeBlocks[Number(codeMatch[1])]);
      i += 1;
      continue;
    }

    if (line.startsWith("#### ")) {
      blocks.push("<h4>" + formatInlineMarkdown(line.slice(5)) + "</h4>");
      i += 1;
      continue;
    }
    if (line.startsWith("### ") || line.startsWith("## ")) {
      const headingText = line.startsWith("### ")
        ? line.slice(4)
        : line.slice(3);
      blocks.push("<h3>" + formatInlineMarkdown(headingText) + "</h3>");
      i += 1;
      continue;
    }

    if (
      line.includes("|") &&
      i + 1 < lines.length &&
      /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])
    ) {
      const splitRow = function (rowStr) {
        return rowStr
          .trim()
          .replace(/^\||\|$/g, "")
          .split("|")
          .map(function (cell) {
            return formatInlineMarkdown(cell.trim());
          });
      };

      const headers = splitRow(lines[i]);
      i += 2;
      const rows = [];
      while (
        i < lines.length &&
        lines[i].trim().includes("|") &&
        !lines[i].trim().startsWith("```")
      ) {
        rows.push(splitRow(lines[i]));
        i += 1;
      }
      const thead =
        "<thead><tr>" +
        headers
          .map(function (h) {
            return "<th>" + h + "</th>";
          })
          .join("") +
        "</tr></thead>";
      const tbody =
        "<tbody>" +
        rows
          .map(function (r) {
            return (
              "<tr>" +
              r
                .map(function (cell) {
                  return "<td>" + cell + "</td>";
                })
                .join("") +
              "</tr>"
            );
          })
          .join("") +
        "</tbody>";
      blocks.push("<table>" + thead + tbody + "</table>");
      continue;
    }

    if (/^[-*+]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        items.push(
          "<li>" +
            formatInlineMarkdown(lines[i].trim().replace(/^[-*+]\s+/, "")) +
            "</li>",
        );
        i += 1;
      }
      blocks.push("<ul>" + items.join("") + "</ul>");
      continue;
    }

    if (/^\d+\.\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(
          "<li>" +
            formatInlineMarkdown(lines[i].trim().replace(/^\d+\.\s+/, "")) +
            "</li>",
        );
        i += 1;
      }
      blocks.push("<ol>" + items.join("") + "</ol>");
      continue;
    }

    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^-{3,}$/.test(lines[i].trim()) &&
      !/^#{2,4}\s+/.test(lines[i].trim()) &&
      !/^\s*[-*+]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i]) &&
      !/^\s*@@CODEBLOCK_\d+@@\s*$/.test(lines[i])
    ) {
      paraLines.push(formatInlineMarkdown(lines[i].trim()));
      i += 1;
    }
    if (paraLines.length) {
      blocks.push("<p>" + paraLines.join(" ") + "</p>");
    }
  }

  return blocks.join("");
}

function renderMessages() {
  if (!els.messagesContainer) return;
  els.messagesContainer.innerHTML = "";
  if (!state.messages.length) {
    els.messagesContainer.innerHTML =
      '<div class="empty-state">Start a conversation in <strong>General Chat</strong>, or upload a PDF and switch to <strong>Document Q&amp;A</strong> for cited answers from your files.</div>';
    return;
  }

  for (const msg of state.messages) {
    const card = document.createElement("div");
    const isUser = msg.role === "user";
    card.className =
      "message-card " + (isUser ? "message-user" : "message-assistant");

    const modeLabel = isUser
      ? "You"
      : "FolioQA · " + (msg.mode === "qa" ? "Doc Q&A" : "General");
    let citationsHtml = "";
    if (!isUser && Array.isArray(msg.citations) && msg.citations.length > 0) {
      const items = msg.citations
        .map(function (c) {
          return (
            '<div class="citation-item"><strong>[' +
            escapeHtml(c.doc_name) +
            ", Page " +
            c.page +
            "]</strong> — " +
            escapeHtml(c.excerpt) +
            "</div>"
          );
        })
        .join("");
      citationsHtml =
        '<div class="citations-box"><div class="citations-title">Sources</div>' +
        items +
        "</div>";
    }

    const bodyHtml = isUser
      ? "<p>" + formatInlineMarkdown(msg.content) + "</p>"
      : renderMarkdown(msg.content);

    card.innerHTML =
      '<div class="message-meta">' +
      modeLabel +
      '</div><div class="message-body">' +
      bodyHtml +
      "</div>" +
      citationsHtml;
    els.messagesContainer.appendChild(card);
  }

  els.messagesContainer.scrollTop = els.messagesContainer.scrollHeight;
}

async function handleChatSubmit(event) {
  event.preventDefault();
  if (!state.activeSessionId || !els.chatInput) return;
  const text = els.chatInput.value.trim();
  if (!text) return;

  els.chatInput.value = "";
  if (els.sendBtn) els.sendBtn.disabled = true;

  state.messages.push({
    id: "temp-" + Date.now(),
    session_id: state.activeSessionId,
    role: "user",
    content: text,
    mode: state.mode,
    citations: [],
  });
  renderMessages();

  try {
    const reply = await apiFetch("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        session_id: state.activeSessionId,
        message: text,
        mode: state.mode,
      }),
    });
    state.messages.push(reply);
    renderMessages();
  } catch (err) {
    state.messages.push({
      id: "err-" + Date.now(),
      session_id: state.activeSessionId,
      role: "assistant",
      content: "Error: " + err.message,
      mode: state.mode,
      citations: [],
    });
    renderMessages();
  } finally {
    if (els.sendBtn) els.sendBtn.disabled = false;
    els.chatInput.focus();
  }
}

function showChatPane() {
  if (els.quizPane) els.quizPane.classList.add("hidden");
  if (els.chatPane) els.chatPane.classList.remove("hidden");
}

async function showQuizPane() {
  if (els.chatPane) els.chatPane.classList.add("hidden");
  if (els.quizPane) els.quizPane.classList.remove("hidden");
  if (state.activeSessionId) {
    try {
      state.documents = await apiFetch(
        "/api/documents/" + state.activeSessionId,
      );
      renderDocuments();
    } catch (_err) {
      // Keep current document list if fetch fails
    }
  }
}

function resetQuizView() {
  state.quizQuestions = [];
  state.answeredMap = {};
  if (els.quizQuestions) els.quizQuestions.innerHTML = "";
  if (els.quizScore) els.quizScore.classList.add("hidden");
  if (els.quizStatus) els.quizStatus.classList.add("hidden");
}

async function handleGenerateQuiz(event) {
  event.preventDefault();
  if (!state.activeSessionId) return;

  resetQuizView();
  if (els.generateQuizSubmit) els.generateQuizSubmit.disabled = true;
  if (els.quizStatus) {
    els.quizStatus.textContent =
      "Reading session documents and generating questions...";
    els.quizStatus.classList.remove("hidden");
  }

  try {
    state.documents = await apiFetch("/api/documents/" + state.activeSessionId);
    renderDocuments();

    const topicVal =
      els.quizTopic && els.quizTopic.value ? els.quizTopic.value.trim() : "";
    const countVal = els.quizCount ? Number(els.quizCount.value) : 5;

    const data = await apiFetch("/api/quiz/generate", {
      method: "POST",
      body: JSON.stringify({
        session_id: state.activeSessionId,
        topic: topicVal || null,
        num_questions: countVal,
      }),
    });

    state.quizQuestions = data.questions || [];
    if (els.quizStatus) els.quizStatus.classList.add("hidden");
    renderQuizQuestions();
  } catch (err) {
    if (els.quizStatus) els.quizStatus.textContent = err.message;
  } finally {
    if (els.generateQuizSubmit) els.generateQuizSubmit.disabled = false;
  }
}

function renderQuizQuestions() {
  if (!els.quizQuestions) return;
  els.quizQuestions.innerHTML = "";

  state.quizQuestions.forEach(function (q, qIdx) {
    const card = document.createElement("div");
    card.className = "question-card";

    const optionsHtml = q.options
      .map(function (opt, oIdx) {
        return (
          '<button type="button" class="option-btn" data-q="' +
          qIdx +
          '" data-o="' +
          oIdx +
          '">' +
          String.fromCharCode(65 + oIdx) +
          ". " +
          escapeHtml(opt) +
          "</button>"
        );
      })
      .join("");

    card.innerHTML =
      '<div class="question-prompt">' +
      (qIdx + 1) +
      ". " +
      escapeHtml(q.question) +
      '</div><div class="options-list">' +
      optionsHtml +
      '</div><div id="feedback-' +
      qIdx +
      '" class="question-feedback hidden"></div>';

    card.querySelectorAll(".option-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        handleSelectAnswer(qIdx, Number(btn.dataset.o), card);
      });
    });

    els.quizQuestions.appendChild(card);
  });
}

function handleSelectAnswer(qIdx, selectedOption, cardEl) {
  const q = state.quizQuestions[qIdx];
  if (!q || state.answeredMap[qIdx] !== undefined) return;

  state.answeredMap[qIdx] = selectedOption;
  const buttons = cardEl.querySelectorAll(".option-btn");
  buttons.forEach(function (btn, idx) {
    btn.disabled = true;
    if (idx === q.correct_index) btn.classList.add("correct");
    else if (idx === selectedOption) btn.classList.add("incorrect");
  });

  const feedbackEl = document.getElementById("feedback-" + qIdx);
  if (feedbackEl) {
    const isRight = selectedOption === q.correct_index;
    feedbackEl.innerHTML =
      "<strong>" +
      (isRight ? "Correct" : "Not quite") +
      ":</strong> " +
      escapeHtml(q.explanation) +
      " <em>(" +
      escapeHtml(q.source_doc) +
      ", p. " +
      q.source_page +
      ")</em>";
    feedbackEl.classList.remove("hidden");
  }

  if (
    Object.keys(state.answeredMap).length === state.quizQuestions.length &&
    els.quizScore
  ) {
    const score = Object.entries(state.answeredMap).filter(function (entry) {
      return state.quizQuestions[Number(entry[0])].correct_index === entry[1];
    }).length;
    els.quizScore.textContent =
      "Quiz Complete — Score: " + score + " / " + state.quizQuestions.length;
    els.quizScore.classList.remove("hidden");
  }
}

function escapeHtml(value) {
  return String(value == null ? "" : value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

// Event Listeners
if (els.tabLogin) {
  els.tabLogin.onclick = function () {
    setAuthTab("login");
  };
  els.tabLogin.addEventListener("click", function () {
    setAuthTab("login");
  });
}
if (els.tabRegister) {
  els.tabRegister.onclick = function () {
    setAuthTab("register");
  };
  els.tabRegister.addEventListener("click", function () {
    setAuthTab("register");
  });
}
if (els.authForm) els.authForm.addEventListener("submit", handleAuthSubmit);
if (els.logoutBtn) els.logoutBtn.addEventListener("click", logout);
if (els.newSessionBtn) {
  els.newSessionBtn.addEventListener("click", function () {
    createNewSession();
  });
}
if (els.modeChatbot) {
  els.modeChatbot.addEventListener("click", function () {
    setMode("chatbot", true);
  });
}
if (els.modeQa) {
  els.modeQa.addEventListener("click", function () {
    setMode("qa", true);
  });
}
if (els.pdfInput) els.pdfInput.addEventListener("change", handlePdfUpload);
if (els.chatForm) els.chatForm.addEventListener("submit", handleChatSubmit);
if (els.openQuizBtn) els.openQuizBtn.addEventListener("click", showQuizPane);
if (els.closeQuizBtn) els.closeQuizBtn.addEventListener("click", showChatPane);
if (els.quizConfigForm)
  els.quizConfigForm.addEventListener("submit", handleGenerateQuiz);

if (els.chatInput) {
  els.chatInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (els.chatForm) els.chatForm.requestSubmit();
    }
  });
}

// Boot
showAuthScreen();
if (state.token) {
  enterApp().catch(function () {
    logout();
  });
}
