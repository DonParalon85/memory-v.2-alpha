"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const MEMORY_TYPES = ["fact", "decision", "constraint", "preference", "goal", "config"];
const AGENTS = ["none", "opencode", "claude", "cursor", "other"];

const state = {
  lang: "ru",
  settings: null,
  meta: null,
  onboardingOpen: false,
  health: "unknown",
  projects: [],
  projectId: null,
  context: null,
  conversations: [],
  conversationId: null,
  messages: [],
  messageTotal: 0,
  messageHasMore: false,
  messageBeforeId: null,
  includeDeleted: false,
  hideTools: false,
  dirty: false,
  tab: "memories",
};

/* ------------------------------------------------------------------ */
/* translations                                                        */
/* ------------------------------------------------------------------ */

const I18N = {
  ru: {
    app_title: "Memory v2",
    health_checking: "проверка…",
    health_ok: "API работает",
    health_bad: "API недоступен",
    search_placeholder: "Поиск по памяти и сообщениям…",
    search: "Найти",
    refresh: "Обновить",
    settings: "Настройки",
    projects: "Проекты",
    new_project: "Новый проект",
    new_conversation: "+ Беседа",
    select_project: "Выберите проект слева.",
    no_projects: "Проектов пока нет",
    tab_memories: "Память",
    tab_conversations: "Беседы",
    tab_triggers: "Триггеры",
    tab_search: "Поиск",
    add_record: "Добавить запись",
    records_count: "{n} записей",
    type: "Тип",
    importance: "Важность",
    content: "Содержание",
    save: "Сохранить",
    cancel: "Отмена",
    back: "← К списку",
    empty_memory: "Память проекта пока пуста. Добавьте первую запись.",
    empty_conversations: "Бесед пока нет.",
    confirm: "Подтвердить",
    archive: "В архив",
    delete: "Удалить",
    delete_project: "Удалить проект",
    confirm_delete_project: "Удалить проект со всеми беседами и памятью?",
    confirm_delete_memory: "Удалить запись без возможности восстановления?",
    status_confirmed: "подтверждено",
    status_proposed: "предложено",
    status_deprecated: "в архиве",
    search_searching: "Ищу…",
    search_empty: "Ничего не найдено.",
    search_status: "«{q}»: найдено {m} записей и {c} сообщений (режим: {mode})",
    conversation_messages: "{source} · сообщений: {n}",
    triggers_hint: "Строки вида «Новый проект: Дом», «Запомни: …», «Решение: …», «Ограничение: …»; English: New project / Remember / Decision / Constraint.",
    triggers_preview: "Проверить",
    triggers_apply: "Применить",
    triggers_actions: "Распознано действий: {n}",
    triggers_none: "Триггерных фраз не найдено.",
    trigger_project_created: "проект создан",
    trigger_project_existing: "проект уже есть",
    trigger_created: "записано",
    trigger_duplicate: "дубликат",
    trigger_skipped: "пропущено",
    settings_title: "Настройки",
    settings_intro: "Язык, ИИ-агент и триггеры. ИИ не обязателен: проекты, память и беседы редактируются вручную. Настройки хранятся в самой Memory.",
    onboarding_title: "Первый запуск",
    onboarding_intro: "Выберите язык и способ подключения ИИ. ИИ не обязателен — всё можно вести вручную в браузере. Это можно изменить позже.",
    language: "Язык / Language",
    ai_agent: "ИИ-агент",
    mcp_hint: "Вставьте этот блок в конфиг клиента (Claude Desktop, Cursor, Cline, Continue…).",
    copy: "Копировать",
    copied: "Скопировано",
    triggers_enabled: "Обрабатывать триггерные фразы",
    close: "Закрыть",
    agent_badge: "ИИ: {name}",
    agent_none: "не подключён",
    agent_opencode: "OpenCode",
    agent_claude: "Claude Desktop",
    agent_cursor: "Cursor",
    agent_other: "другой MCP-клиент",
    prompt_project_name: "Название нового проекта:",
    prompt_project_desc: "Описание (необязательно):",
    prompt_conversation: "Название беседы:",
    saved: "Сохранено",
    settings_saved: "Настройки сохранены",
    project_created: "Проект создан",
    project_deleted: "Проект удалён",
    memory_saved: "Запись сохранена",
    memory_deleted: "Запись удалена",
    memory_confirmed: "Запись подтверждена",
    memory_archived: "Запись отправлена в архив",
    conversation_created: "Беседа создана",
    updated: "Обновлено",
    type_fact: "Факт",
    type_decision: "Решение",
    type_constraint: "Ограничение",
    type_preference: "Предпочтение",
    type_goal: "Цель",
    type_config: "Конфигурация",
    extension_label: "Установить расширение для Chrome/Edge",
    extension_howto: "Как установить",
    extension_title: "Расширение для браузера",
    extension_intro: "Скачайте архив, распакуйте и загрузите папку в Chrome — после этого выделенный текст сохраняется правым кликом.",
    extension_step_1: "Скачайте ZIP и распакуйте в любую папку.",
    extension_step_2: "Откройте chrome://extensions (или edge://extensions).",
    extension_step_3: "Включите «Режим разработчика».",
    extension_step_4: "Нажмите «Загрузить распакованное» и выберите папку memory-v2-extension.",
    extension_step_5: "В настройках расширения проверьте адрес API и токен.",
    extension_step_6: "Закрепите иконку Memory на панели браузера: Extensions → булавка.",
    extension_note: "Chrome не разрешает сайту устанавливать расширения автоматически — это ограничение браузера, установка занимает около минуты.",
    extension_download: "Скачать ZIP",
    extension_confirm: "Я установил расширение",
    extension_done: "Готово",
    extension_status_installed: "расширение отмечено как установленное",
    extension_status_missing: "расширение не установлено",
    extension_what: "Что это даёт: выделяете текст на любой странице и правым кликом отправляете его в Memory — в новый проект или существующий. Сохраняются текст, заголовок и ссылка. Ещё два способа: наберите «mem» в адресной строке (Tab) или нажмите иконку расширения. Всё локально, без облака и без ИИ.",
    extension_cap_1: "Пункт Memory v2.0 в меню правого клика и список проектов",
    extension_cap_2: "Три шага: выделить → правый клик → запись в Memory",
    trigger_search_hint: "Похоже на триггерную фразу. Можно применить её прямо отсюда.",
    trigger_search_applied: "Триггер применён: проектов {p}, записей {m}",
    edit: "Изменить",
    rename: "Переименовать",
    send: "Добавить",
    role: "Роль",
    project_name: "Название",
    project_description: "Описание",
    confidence: "Уверенность",
    title_field: "Заголовок",
    edit_project_title: "Редактирование проекта",
    edit_memory_title: "Редактирование записи",
    rename_conversation: "Название беседы",
    project_updated: "Проект обновлён",
    conversation_updated: "Беседа обновлена",
    message_saved: "Сообщение сохранено",
    message_deleted: "Сообщение удалено",
    conversation_deleted: "Беседа удалена",
    confirm_delete_conversation: "Удалить беседу со всеми сообщениями?",
    confirm_delete_message: "Удалить сообщение?",

    backup: "Резервная копия",
    backup_done: "Бэкап создан: {path}",
    backup_failed: "Не удалось создать бэкап",
    show_deleted: "Удалённые",
    hide_tools: "Скрыть tool-вызовы",
    load_earlier: "Загрузить ранее",
    edited: "изменено",
    deleted: "удалено",
    history: "История",
    restore: "Восстановить",
    restore_revision: "Вернуть эту версию",
    branch_search: "Поиск по ветке",
    branch_search_empty: "В этой ветке ничего не найдено.",
    conflict: "Сообщение уже изменили. Обновите и попробуйте снова.",
    reason: "Причина (необязательно)",
    history_empty: "История правок пуста.",
    unsaved_changes: "Есть несохранённые изменения. Закрыть?",
    export_json: "Экспорт JSON",
    message_empty: "Текст сообщения пуст.",
  },
  en: {
    app_title: "Memory v2",
    health_checking: "checking…",
    health_ok: "API is up",
    health_bad: "API is unreachable",
    search_placeholder: "Search memories and messages…",
    search: "Search",
    refresh: "Refresh",
    settings: "Settings",
    projects: "Projects",
    new_project: "New project",
    new_conversation: "+ Chat",
    select_project: "Select a project on the left.",
    no_projects: "No projects yet",
    tab_memories: "Memory",
    tab_conversations: "Chats",
    tab_triggers: "Triggers",
    tab_search: "Search",
    add_record: "Add record",
    records_count: "{n} records",
    type: "Type",
    importance: "Importance",
    content: "Content",
    save: "Save",
    cancel: "Cancel",
    back: "← Back to list",
    empty_memory: "This project has no memory yet. Add the first record.",
    empty_conversations: "No chats yet.",
    confirm: "Confirm",
    archive: "Archive",
    delete: "Delete",
    delete_project: "Delete project",
    confirm_delete_project: "Delete the project with all chats and memory?",
    confirm_delete_memory: "Delete this record permanently?",
    status_confirmed: "confirmed",
    status_proposed: "proposed",
    status_deprecated: "archived",
    search_searching: "Searching…",
    search_empty: "Nothing found.",
    search_status: "“{q}”: {m} records and {c} messages (mode: {mode})",
    conversation_messages: "{source} · messages: {n}",
    triggers_hint: "Lines like “New project: Home”, “Remember: …”, “Decision: …”, “Constraint: …”; Russian forms are supported too.",
    triggers_preview: "Preview",
    triggers_apply: "Apply",
    triggers_actions: "Detected actions: {n}",
    triggers_none: "No trigger phrases found.",
    trigger_project_created: "project created",
    trigger_project_existing: "project exists",
    trigger_created: "saved",
    trigger_duplicate: "duplicate",
    trigger_skipped: "skipped",
    settings_title: "Settings",
    settings_intro: "Language, AI agent and triggers. AI is optional: projects, memory and chats can be edited manually. Settings are stored in Memory itself.",
    onboarding_title: "First run",
    onboarding_intro: "Choose a language and how the AI connects. AI is optional — everything works manually in the browser. You can change this later.",
    language: "Language / Язык",
    ai_agent: "AI agent",
    mcp_hint: "Paste this block into your client config (Claude Desktop, Cursor, Cline, Continue…).",
    copy: "Copy",
    copied: "Copied",
    triggers_enabled: "Process trigger phrases",
    close: "Close",
    agent_badge: "AI: {name}",
    agent_none: "not connected",
    agent_opencode: "OpenCode",
    agent_claude: "Claude Desktop",
    agent_cursor: "Cursor",
    agent_other: "other MCP client",
    prompt_project_name: "New project name:",
    prompt_project_desc: "Description (optional):",
    prompt_conversation: "Chat title:",
    saved: "Saved",
    settings_saved: "Settings saved",
    project_created: "Project created",
    project_deleted: "Project deleted",
    memory_saved: "Record saved",
    memory_deleted: "Record deleted",
    memory_confirmed: "Record confirmed",
    memory_archived: "Record archived",
    conversation_created: "Chat created",
    updated: "Updated",
    type_fact: "Fact",
    type_decision: "Decision",
    type_constraint: "Constraint",
    type_preference: "Preference",
    type_goal: "Goal",
    type_config: "Config",
    extension_label: "Install the Chrome/Edge extension",
    extension_howto: "How to install",
    extension_title: "Browser extension",
    extension_intro: "Download the archive, unpack it and load the folder in Chrome — then selected text is saved with a right click.",
    extension_step_1: "Download the ZIP and unpack it anywhere.",
    extension_step_2: "Open chrome://extensions (or edge://extensions).",
    extension_step_3: "Turn on Developer mode.",
    extension_step_4: "Click “Load unpacked” and choose the memory-v2-extension folder.",
    extension_step_5: "Check the API address and token in the extension settings.",
    extension_step_6: "Pin the Memory icon to the browser toolbar: Extensions → pin.",
    extension_note: "Chrome does not let a website install extensions automatically; this is a browser restriction and takes about a minute.",
    extension_download: "Download ZIP",
    extension_confirm: "I installed the extension",
    extension_done: "Done",
    extension_status_installed: "extension marked as installed",
    extension_status_missing: "extension is not installed",
    extension_what: "What it does: select text on any page and send it to Memory with a right click — into a new or existing project. Text, page title and URL are saved. Two more ways: type “mem” in the address bar (Tab) or click the extension icon. Everything stays local: no cloud, no AI.",
    extension_cap_1: "Memory v2.0 in the browser context menu with the project list",
    extension_cap_2: "Three steps: select → right click → a record in Memory",
    trigger_search_hint: "This looks like a trigger phrase. You can apply it right here.",
    trigger_search_applied: "Trigger applied: {p} projects, {m} records",
    edit: "Edit",
    rename: "Rename",
    send: "Add",
    role: "Role",
    project_name: "Name",
    project_description: "Description",
    confidence: "Confidence",
    title_field: "Title",
    edit_project_title: "Edit project",
    edit_memory_title: "Edit record",
    rename_conversation: "Chat title",
    project_updated: "Project updated",
    conversation_updated: "Chat updated",
    message_saved: "Message saved",
    message_deleted: "Message deleted",
    conversation_deleted: "Chat deleted",
    confirm_delete_conversation: "Delete the chat with all messages?",
    confirm_delete_message: "Delete this message?",

    backup: "Backup",
    backup_done: "Backup created: {path}",
    backup_failed: "Backup failed",
    show_deleted: "Deleted",
    hide_tools: "Hide tool calls",
    load_earlier: "Load earlier",
    edited: "edited",
    deleted: "deleted",
    history: "History",
    restore: "Restore",
    restore_revision: "Restore this revision",
    branch_search: "Search in branch",
    branch_search_empty: "Nothing found in this branch.",
    conflict: "Message was changed. Reload and try again.",
    reason: "Reason (optional)",
    history_empty: "No edits yet.",
    unsaved_changes: "There are unsaved changes. Close?",
    export_json: "Export JSON",
    message_empty: "Message text is empty.",
  },
};

function t(key, params) {
  const dict = I18N[state.lang] || I18N.ru;
  let text = dict[key] !== undefined ? dict[key] : I18N.ru[key] !== undefined ? I18N.ru[key] : key;
  if (params) {
    for (const [name, value] of Object.entries(params)) {
      text = text.replace(new RegExp("\\{" + name + "\\}", "g"), String(value));
    }
  }
  return text;
}

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatContent(text) {
  return escapeHtml(text)
    .split("\n")
    .map((line) => (line.startsWith("[tool] ") ? `<span class="tool-line">${line}</span>` : line))
    .join("\n");
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json; charset=utf-8" },
    ...options,
  });
  if (!response.ok) {
    let detail = response.status + " " + response.statusText;
    try {
      const data = await response.json();
      if (data && data.detail) {
        detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch (_) {
      /* ignore */
    }
    throw new Error(detail);
  }
  if (response.status === 204) return null;
  return response.json();
}

let toastTimer = null;
function toast(message, isError = false) {
  const node = $("#toast");
  node.textContent = message;
  node.classList.toggle("error", Boolean(isError));
  node.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.add("hidden"), 4200);
}

async function guard(action, successMessage) {
  try {
    const result = await action();
    if (successMessage) toast(successMessage);
    return result;
  } catch (error) {
    toast(String(error.message || error), true);
    return undefined;
  }
}

/* ------------------------------------------------------------------ */
/* language + static labels                                            */
/* ------------------------------------------------------------------ */

function setText(id, key) {
  const node = document.getElementById(id);
  if (node) node.textContent = t(key);
}

function buildMemoryTypes() {
  const select = $("#memory-type");
  const current = select.value || "fact";
  select.innerHTML = "";
  for (const type of MEMORY_TYPES) {
    const option = document.createElement("option");
    option.value = type;
    option.textContent = t("type_" + type);
    select.appendChild(option);
  }
  select.value = current;
}

function buildAgentOptions() {
  const select = $("#set-agent");
  const current = select.value || (state.settings && state.settings.ai_agent) || "none";
  select.innerHTML = "";
  for (const agent of AGENTS) {
    const option = document.createElement("option");
    option.value = agent;
    option.textContent = t("agent_" + agent);
    select.appendChild(option);
  }
  select.value = current;
}

function updateAgentBadge() {
  const agent = (state.settings && state.settings.ai_agent) || "none";
  $("#agent-badge").textContent = t("agent_badge", { name: t("agent_" + agent) });
}

function updateHealthLabel() {
  const node = $("#health");
  node.className = "health" + (state.health === "ok" ? " ok" : state.health === "bad" ? " bad" : "");
  node.lastElementChild.textContent =
    state.health === "ok"
      ? t("health_ok")
      : state.health === "bad"
        ? t("health_bad")
        : t("health_checking");
}

function applyLanguage() {
  document.documentElement.lang = state.lang;
  document.title = t("app_title");
  $("#search-input").placeholder = t("search_placeholder");
  setText("search-btn", "search");
  setText("settings-label", "settings");
  setText("projects-title", "projects");
  setText("new-conversation-btn", "new_conversation");
  setText("export-project-btn", "export_json");
  setText("show-deleted-label", "show_deleted");
  setText("hide-tools-label", "hide_tools");
  setText("load-earlier", "load_earlier");
  setText("history-title", "history");
  setText("history-close", "close");
  $("#branch-search-input").placeholder = t("branch_search");
  $("#backup-btn").title = t("backup");
  setText("tab-btn-memories", "tab_memories");
  setText("tab-btn-conversations", "tab_conversations");
  setText("tab-btn-triggers", "tab_triggers");
  setText("tab-btn-search", "tab_search");
  setText("add-memory-toggle", "add_record");
  setText("label-type", "type");
  setText("label-importance", "importance");
  setText("label-content", "content");
  setText("memory-save", "save");
  setText("memory-cancel", "cancel");
  setText("conversation-back", "back");
  setText("triggers-hint", "triggers_hint");
  setText("triggers-preview-btn", "triggers_preview");
  setText("triggers-apply-btn", "triggers_apply");
  setText("label-language", "language");
  setText("label-agent", "ai_agent");
  setText("label-triggers", "triggers_enabled");
  setText("settings-save", "save");
  setText("settings-close", "close");
  setText("mcp-copy", "copy");
  setText("mcp-hint", "mcp_hint");
  setText("label-extension", "extension_label");
  setText("ext-open", "extension_howto");
  setText("ext-title", "extension_title");
  setText("ext-intro", "extension_intro");
  setText("ext-what", "extension_what");
  setText("ext-cap-1", "extension_cap_1");
  setText("ext-cap-2", "extension_cap_2");
  setText("ext-note", "extension_note");
  setText("ext-download", "extension_download");
  setText("ext-confirm-label", "extension_confirm");
  setText("ext-save", "extension_done");
  setText("ext-close", "close");
  buildExtensionSteps();
  updateExtensionStatus();
  $("#new-project-btn").title = t("new_project");
  $("#refresh-btn").title = t("refresh");
  $("#settings-btn").title = t("settings");
  updateAgentBadge();
  updateHealthLabel();
  buildMemoryTypes();
  buildAgentOptions();
  renderProjects();
  renderProjectHead();
  renderMemories();
  renderConversations();
  if (state.context) {
    $("#memories-count").textContent = t("records_count", {
      n: (state.context.memories || []).length,
    });
  }
}

/* ------------------------------------------------------------------ */
/* health                                                              */
/* ------------------------------------------------------------------ */

async function loadHealth() {
  try {
    const data = await api("/health");
    state.health = data.status === "healthy" ? "ok" : "bad";
  } catch (_) {
    state.health = "bad";
  }
  updateHealthLabel();
}

/* ------------------------------------------------------------------ */
/* settings                                                            */
/* ------------------------------------------------------------------ */

function renderMcp() {
  const select = $("#set-agent");
  const agent = (select && select.value) || (state.settings && state.settings.ai_agent) || "none";
  const box = $("#mcp-box");
  if (!state.meta || !state.meta.mcp || agent === "none") {
    box.classList.add("hidden");
    return;
  }
  box.classList.remove("hidden");
  $("#mcp-config").textContent = JSON.stringify({ mcpServers: { "memory-v2": state.meta.mcp } }, null, 2);
}

function openSettings(onboarding) {
  state.onboardingOpen = Boolean(onboarding);
  const settings = state.settings || { language: "ru", ai_agent: "none", triggers_enabled: true };
  $("#settings-overlay").classList.remove("hidden");
  $("#settings-modal").classList.toggle("onboarding", state.onboardingOpen);
  $("#settings-title").textContent = state.onboardingOpen ? t("onboarding_title") : t("settings_title");
  $("#settings-intro").textContent = state.onboardingOpen ? t("onboarding_intro") : t("settings_intro");
  $("#settings-close").classList.toggle("hidden", state.onboardingOpen);
  buildAgentOptions();
  $("#set-language").value = settings.language;
  $("#set-agent").value = settings.ai_agent;
  $("#set-triggers").checked = Boolean(settings.triggers_enabled);
  $("#extension-check-row").classList.toggle("hidden", !state.onboardingOpen);
  $("#set-extension").checked = !(settings && settings.extension_installed);
  updateExtensionStatus();
  renderMcp();
}

function closeSettings() {
  if (state.onboardingOpen) return;
  $("#settings-overlay").classList.add("hidden");
}

async function saveSettings() {
  const wantsExtension = state.onboardingOpen && $("#set-extension").checked;
  const payload = {
    language: $("#set-language").value,
    ai_agent: $("#set-agent").value,
    triggers_enabled: $("#set-triggers").checked,
    onboarding_done: true,
  };
  const result = await guard(async () =>
    api("/settings", { method: "PUT", body: JSON.stringify(payload) })
  );
  if (!result) return;
  state.settings = result.settings;
  state.lang = result.settings.language;
  state.onboardingOpen = false;
  $("#settings-overlay").classList.add("hidden");
  applyLanguage();
  toast(t("settings_saved"));
  if (wantsExtension) openExtension();
}

async function loadSettings() {
  const data = await api("/settings");
  state.settings = data.settings;
  state.meta = {
    agents: data.ai_agents,
    languages: data.languages,
    mcp: data.mcp,
    extension: data.extension,
  };
  state.lang = data.settings.language || "ru";
  applyLanguage();
  if (!data.settings.onboarding_done) openSettings(true);
}

/* ------------------------------------------------------------------ */
/* generic edit modal                                                  */
/* ------------------------------------------------------------------ */

function openEdit(config) {
  state.editOnSave = config.onSave;
  $("#edit-title").textContent = config.title;
  const body = $("#edit-body");
  body.innerHTML = "";

  for (const field of config.fields || []) {
    const label = document.createElement("label");
    const caption = document.createElement("span");
    caption.textContent = field.label;
    label.appendChild(caption);

    let input;
    if (field.type === "textarea") {
      input = document.createElement("textarea");
      input.rows = 4;
    } else if (field.type === "select") {
      input = document.createElement("select");
      for (const option of field.options || []) {
        const node = document.createElement("option");
        node.value = option.value;
        node.textContent = option.label;
        input.appendChild(node);
      }
    } else {
      input = document.createElement("input");
      input.type = field.type || "text";
      if (field.min !== undefined) input.min = field.min;
      if (field.max !== undefined) input.max = field.max;
    }
    input.id = "edit-field-" + field.name;
    input.value = field.value ?? "";
    label.appendChild(input);
    body.appendChild(label);
  }

  $("#edit-overlay").classList.remove("hidden");
  const first = body.querySelector("input, textarea, select");
  if (first) first.focus();
}

function closeEdit() {
  state.editOnSave = null;
  $("#edit-overlay").classList.add("hidden");
}

async function saveEdit() {
  if (!state.editOnSave) return;
  const values = {};
  for (const input of $$("#edit-body [id^='edit-field-']")) {
    values[input.id.replace("edit-field-", "")] = input.value;
  }
  const done = await guard(() => state.editOnSave(values));
  if (done) closeEdit();
}

async function copyMcp() {
  const text = $("#mcp-config").textContent;
  try {
    await navigator.clipboard.writeText(text);
    toast(t("copied"));
  } catch (_) {
    toast(t("copy") + ": Ctrl+C", true);
  }
}

/* ------------------------------------------------------------------ */
/* browser extension                                                   */
/* ------------------------------------------------------------------ */

function buildExtensionSteps() {
  const list = $("#ext-steps");
  list.innerHTML = "";
  for (let index = 1; index <= 6; index += 1) {
    const item = document.createElement("li");
    item.textContent = t("extension_step_" + index);
    list.appendChild(item);
  }
}

function updateExtensionStatus() {
  const installed = Boolean(state.settings && state.settings.extension_installed);
  $("#ext-status").textContent = t(
    installed ? "extension_status_installed" : "extension_status_missing"
  );
}

function openExtension() {
  $("#ext-overlay").classList.remove("hidden");
  $("#ext-confirm").checked = Boolean(state.settings && state.settings.extension_installed);
  const info = (state.meta && state.meta.extension) || { available: true, url: "/extension.zip" };
  $("#ext-download").href = info.url || "/extension.zip";
  $("#ext-download").classList.toggle("hidden", info.available === false);
  buildExtensionSteps();
}

function closeExtension() {
  $("#ext-overlay").classList.add("hidden");
}

async function saveExtension() {
  const installed = $("#ext-confirm").checked;
  const result = await guard(async () =>
    api("/settings", {
      method: "PUT",
      body: JSON.stringify({ extension_installed: installed }),
    })
  );
  if (!result) return;
  state.settings = result.settings;
  updateExtensionStatus();
  closeExtension();
  toast(t("settings_saved"));
}

/* ------------------------------------------------------------------ */
/* projects                                                            */
/* ------------------------------------------------------------------ */

function renderProjects() {
  const list = $("#project-list");
  list.innerHTML = "";
  for (const project of state.projects) {
    const item = document.createElement("li");
    item.className = project.id === state.projectId ? "active" : "";
    item.innerHTML =
      `<span class="name">${escapeHtml(project.name)}</span>` +
      `<span class="sub">${escapeHtml(project.status || "")}</span>`;
    item.addEventListener("click", () => selectProject(project.id));
    list.appendChild(item);
  }
  if (!state.projects.length) {
    list.innerHTML = `<li class="muted">${escapeHtml(t("no_projects"))}</li>`;
  }
}

function renderProjectHead() {
  const head = $("#project-head");
  const context = state.context;
  if (!context) {
    head.className = "project-head empty";
    head.innerHTML = `<h1>Memory v2</h1><p>${escapeHtml(t("select_project"))}</p>`;
    return;
  }
  head.className = "project-head";
  head.innerHTML =
    `<h1>${escapeHtml(context.project.name)}</h1>` +
    `<p>${escapeHtml(context.project.description || "")}</p>` +
    `<div class="actions">` +
    `<button class="btn small" id="edit-project-btn" type="button">${escapeHtml(t("edit"))}</button>` +
    `<button class="btn small danger" id="delete-project-btn" type="button">${escapeHtml(t("delete_project"))}</button>` +
    `</div>`;
  $("#edit-project-btn").addEventListener("click", editProject);
  $("#delete-project-btn").addEventListener("click", deleteProject);
}

async function loadProjects() {
  const data = await api("/projects");
  state.projects = data.projects || [];
  renderProjects();
  if (!state.projectId && state.projects.length) {
    await selectProject(state.projects[0].id);
  } else if (state.projectId && !state.projects.some((item) => item.id === state.projectId)) {
    state.projectId = null;
    state.context = null;
    renderProjectHead();
  } else {
    renderProjects();
  }
}

async function selectProject(projectId) {
  state.projectId = projectId;
  state.conversationId = null;
  renderProjects();
  $("#new-conversation-btn").disabled = false;
  $("#export-project-btn").disabled = false;
  await Promise.all([loadContext(), loadConversations()]);
}

async function loadContext() {
  if (!state.projectId) return;
  state.context = await api(`/projects/${state.projectId}/context`);
  renderProjectHead();
  renderMemories();
}

async function createProject() {
  const name = prompt(t("prompt_project_name"));
  if (!name || !name.trim()) return;
  const description = prompt(t("prompt_project_desc")) || "";
  const created = await guard(async () =>
    api("/projects", {
      method: "POST",
      body: JSON.stringify({ name: name.trim(), description: description.trim() || null }),
    })
  );
  if (!created) return;
  toast(t("project_created"));
  await loadProjects();
  if (created.id) await selectProject(created.id);
}

async function deleteProject() {
  if (!state.projectId) return;
  if (!confirm(t("confirm_delete_project"))) return;
  const projectId = state.projectId;
  const ok = await guard(async () => {
    await api(`/projects/${projectId}`, { method: "DELETE" });
    return true;
  });
  if (!ok) return;
  toast(t("project_deleted"));
  state.projectId = null;
  state.context = null;
  state.conversations = [];
  await loadProjects();
}

function editProject() {
  const context = state.context;
  if (!context) return;
  openEdit({
    title: t("edit_project_title"),
    fields: [
      { name: "name", label: t("project_name"), value: context.project.name },
      {
        name: "description",
        label: t("project_description"),
        type: "textarea",
        value: context.project.description || "",
      },
    ],
    onSave: async (values) => {
      const name = values.name.trim();
      if (!name) return false;
      await api(`/projects/${context.project.id}`, {
        method: "PUT",
        body: JSON.stringify({ name, description: values.description }),
      });
      await loadProjects();
      await loadContext();
      toast(t("project_updated"));
      return true;
    },
  });
}

/* ------------------------------------------------------------------ */
/* memories                                                            */
/* ------------------------------------------------------------------ */

function editMemory(memory) {
  openEdit({
    title: t("edit_memory_title"),
    fields: [
      { name: "title", label: t("title_field"), value: memory.title || "" },
      { name: "url", label: "URL", value: memory.url || "" },
      {
        name: "type",
        label: t("type"),
        type: "select",
        value: memory.type,
        options: MEMORY_TYPES.map((value) => ({ value, label: t("type_" + value) })),
      },
      {
        name: "importance",
        label: t("importance"),
        type: "number",
        min: 1,
        max: 10,
        value: memory.importance,
      },
      {
        name: "confidence",
        label: t("confidence"),
        type: "number",
        min: 1,
        max: 10,
        value: memory.confidence,
      },
      { name: "content", label: t("content"), type: "textarea", value: memory.content },
    ],
    onSave: async (values) => {
      const content = values.content.trim();
      if (!content) return false;
      await api(`/memories/${memory.id}`, {
        method: "PUT",
        body: JSON.stringify({
          title: values.title.trim(),
          url: values.url.trim(),
          type: values.type,
          importance: Number(values.importance),
          confidence: Number(values.confidence),
          content,
        }),
      });
      await loadContext();
      toast(t("memory_saved"));
      return true;
    },
  });
}

function memoryCard(memory) {
  const card = document.createElement("article");
  card.className = "card";
  const status = memory.status || "confirmed";
  card.innerHTML =
    `<div><span class="chip ${escapeHtml(memory.type)}">${escapeHtml(t("type_" + memory.type))}</span></div>` +
    (memory.title ? `<div class="memory-title">${escapeHtml(memory.title)}</div>` : "") +
    `<div class="content-text" style="margin-top:8px">${escapeHtml(memory.content)}</div>` +
    (memory.url
      ? `<div class="memory-link"><a href="${escapeHtml(memory.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(memory.url)}</a></div>`
      : "") +
    `<div class="meta">` +
      `<span class="status ${escapeHtml(status)}">${escapeHtml(t("status_" + status))}</span>` +
      `<span>${escapeHtml(t("importance"))} ${memory.importance}/10</span>` +
      `<span>#${memory.id}</span>` +
    `</div>` +
    `<div class="actions"></div>`;

  const actions = card.querySelector(".actions");

  const editButton = document.createElement("button");
  editButton.className = "btn small";
  editButton.textContent = t("edit");
  editButton.addEventListener("click", () => editMemory(memory));
  actions.appendChild(editButton);

  if (status !== "confirmed") {
    const confirmButton = document.createElement("button");
    confirmButton.className = "btn small";
    confirmButton.textContent = t("confirm");
    confirmButton.addEventListener("click", () =>
      guard(async () => {
        await api(`/memories/${memory.id}/confirm`, { method: "POST" });
        await loadContext();
      }, t("memory_confirmed"))
    );
    actions.appendChild(confirmButton);
  }
  if (status !== "deprecated") {
    const archiveButton = document.createElement("button");
    archiveButton.className = "btn small ghost";
    archiveButton.textContent = t("archive");
    archiveButton.addEventListener("click", () =>
      guard(async () => {
        await api(`/memories/${memory.id}/deprecate`, {
          method: "POST",
          body: JSON.stringify({}),
        });
        await loadContext();
      }, t("memory_archived"))
    );
    actions.appendChild(archiveButton);
  }
  const deleteButton = document.createElement("button");
  deleteButton.className = "btn small danger";
  deleteButton.textContent = t("delete");
  deleteButton.addEventListener("click", () => {
    if (!confirm(t("confirm_delete_memory"))) return;
    guard(async () => {
      await api(`/memories/${memory.id}`, { method: "DELETE" });
      await loadContext();
    }, t("memory_deleted"));
  });
  actions.appendChild(deleteButton);
  return card;
}

function renderMemories() {
  const container = $("#memories");
  container.innerHTML = "";
  const memories = (state.context && state.context.memories) || [];
  $("#memories-count").textContent = t("records_count", { n: memories.length });
  if (!memories.length) {
    container.innerHTML = `<div class="card muted">${escapeHtml(t("empty_memory"))}</div>`;
    return;
  }
  const sorted = memories.slice().sort((a, b) => (b.importance || 0) - (a.importance || 0));
  for (const memory of sorted) container.appendChild(memoryCard(memory));
}

async function submitMemory(event) {
  event.preventDefault();
  const content = $("#memory-content").value.trim();
  if (!content || !state.projectId) return;
  await guard(async () => {
    await api("/memories", {
      method: "POST",
      body: JSON.stringify({
        project_id: state.projectId,
        type: $("#memory-type").value,
        content,
        importance: Number($("#memory-importance").value) || 5,
      }),
    });
    $("#memory-content").value = "";
    $("#memory-form").classList.add("hidden");
    await loadContext();
  }, t("memory_saved"));
}

/* ------------------------------------------------------------------ */
/* conversations                                                       */
/* ------------------------------------------------------------------ */

async function loadConversations() {
  if (!state.projectId) return;
  const data = await api(`/conversations?project_id=${state.projectId}`);
  state.conversations = data.conversations || [];
  renderConversations();
}

function renderConversations() {
  const list = $("#conversation-list");
  list.innerHTML = "";
  if (!state.conversations.length) {
    list.innerHTML = `<div class="card muted">${escapeHtml(t("empty_conversations"))}</div>`;
    return;
  }
  for (const conversation of state.conversations) {
    const item = document.createElement("div");
    item.className = "conv-item";
    item.innerHTML =
      `<div><div class="title">${escapeHtml(conversation.title)}</div>` +
      `<div class="sub">${escapeHtml(conversation.source || "—")} · ${escapeHtml(conversation.started_at || "")}</div></div>` +
      `<div class="muted">#${conversation.id}</div>`;
    item.addEventListener("click", () => openConversation(conversation.id));
    list.appendChild(item);
  }
}

async function loadConversationMessages(conversationId, options = {}) {
  const includeDeleted = options.includeDeleted ?? state.includeDeleted;
  const beforeId = options.beforeId ?? null;
  let url = `/conversations/${conversationId}?limit=100&include_deleted=${includeDeleted}`;
  if (beforeId) url += `&before_id=${beforeId}`;
  const data = await api(url);

  state.conversationId = conversationId;
  state.includeDeleted = includeDeleted;
  if (beforeId) {
    state.messages = [...data.messages, ...state.messages];
  } else {
    state.messages = data.messages;
  }
  state.messageTotal = data.total;
  state.messageHasMore = data.has_more;
  state.messageBeforeId = data.next_before_id;

  $("#conversation-title").textContent = data.conversation.title;
  const deleted = data.deleted_count
    ? ` · ${t("deleted")}: ${data.deleted_count}`
    : "";
  $("#conversation-meta").textContent =
    t("conversation_messages", {
      source: data.conversation.source || "—",
      n: data.total,
    }) + deleted;
  $("#load-earlier").classList.toggle("hidden", !data.has_more);
  $("#load-earlier").textContent = t("load_earlier");
  renderMessages();
  return data;
}

async function openConversation(conversationId) {
  if (state.dirty && !confirm(t("unsaved_changes"))) return;
  await guard(async () => {
    $("#conversation-list").classList.add("hidden");
    $("#conversation-view").classList.remove("hidden");
    $("#message-input").value = "";
    $("#branch-search-results").classList.add("hidden");
    state.dirty = false;
    state.messages = [];
    $("#show-deleted").checked = state.includeDeleted;
    $("#hide-tools").checked = state.hideTools;
    await loadConversationMessages(conversationId);
  });
}

function renderMessages() {
  const box = $("#messages");
  box.classList.toggle("hide-tools", state.hideTools);
  box.innerHTML = "";
  if (!state.messages.length) {
    box.innerHTML = `<div class="card muted">${escapeHtml(t("empty_conversations"))}</div>`;
    return;
  }

  for (const message of state.messages) {
    const isEdited = (message.revision || 1) > 1 || message.manual_override;
    const isDeleted = Boolean(message.deleted_at);
    const node = document.createElement("div");
    node.id = "msg-" + message.id;
    node.className =
      "msg " + message.role +
      (isEdited ? " edited" : "") +
      (isDeleted ? " deleted" : "");
    const badges =
      (isEdited ? `<span class="badge-edited">${escapeHtml(t("edited"))}</span>` : "") +
      (isDeleted ? `<span class="badge-deleted">${escapeHtml(t("deleted"))}</span>` : "");
    node.innerHTML =
      `<div class="role">${escapeHtml(message.role)}${badges}</div>` +
      `<div class="body">${formatContent(message.content)}</div>` +
      `<div class="msg-actions"></div>`;

    const actions = node.querySelector(".msg-actions");

    if (isDeleted) {
      const restore = document.createElement("button");
      restore.className = "btn small primary";
      restore.textContent = t("restore");
      restore.addEventListener("click", () =>
        guard(async () => {
          await api(
            `/conversations/${state.conversationId}/messages/${message.id}/restore`,
            { method: "POST" }
          );
          await loadConversationMessages(state.conversationId);
        }, t("restore"))
      );
      actions.append(restore);
    } else {
      const edit = document.createElement("button");
      edit.className = "btn small ghost";
      edit.textContent = t("edit");
      edit.addEventListener("click", () => startMessageEdit(node, message));

      const history = document.createElement("button");
      history.className = "btn small ghost";
      history.textContent = t("history");
      history.addEventListener("click", () => showHistory(message));

      const remove = document.createElement("button");
      remove.className = "btn small danger";
      remove.textContent = t("delete");
      remove.addEventListener("click", () => {
        if (!confirm(t("confirm_delete_message"))) return;
        guard(async () => {
          await api(
            `/conversations/${state.conversationId}/messages/${message.id}`,
            { method: "DELETE" }
          );
          await loadConversationMessages(state.conversationId);
          await loadConversations();
        }, t("message_deleted"));
      });
      actions.append(edit, history, remove);
    }

    box.appendChild(node);
  }
}

function startMessageEdit(node, message) {
  const body = node.querySelector(".body");
  if (!body || body.dataset.editing === "1") return;
  body.dataset.editing = "1";
  const original = body.innerHTML;

  const role = document.createElement("select");
  role.className = "msg-edit-role";
  for (const value of ["user", "assistant", "system", "tool"]) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    role.appendChild(option);
  }
  role.value = message.role;

  const reason = document.createElement("input");
  reason.className = "msg-edit-reason";
  reason.placeholder = t("reason");

  const area = document.createElement("textarea");
  area.className = "msg-edit";
  area.value = message.content;

  const bar = document.createElement("div");
  bar.className = "form-actions";
  const save = document.createElement("button");
  save.className = "btn small primary";
  save.textContent = t("save");
  const cancel = document.createElement("button");
  cancel.className = "btn small ghost";
  cancel.textContent = t("cancel");
  bar.append(save, cancel);

  const closeEdit = () => {
    body.innerHTML = original;
    delete body.dataset.editing;
    state.dirty = false;
  };

  body.innerHTML = "";
  body.append(role, reason, area, bar);
  area.focus();
  state.dirty = false;
  area.addEventListener("input", () => { state.dirty = true; });
  reason.addEventListener("input", () => { state.dirty = true; });

  cancel.addEventListener("click", closeEdit);
  area.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      closeEdit();
    }
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      save.click();
    }
  });

  save.addEventListener("click", async () => {
    const content = area.value.trim();
    if (!content) {
      toast(t("message_empty"), true);
      return;
    }
    try {
      const updated = await api(
        `/conversations/${state.conversationId}/messages/${message.id}`,
        {
          method: "PUT",
          body: JSON.stringify({
            role: role.value,
            content,
            edited_by: "web",
            reason: reason.value.trim() || null,
            expected_revision: message.revision || 1,
          }),
        }
      );
      const index = state.messages.findIndex((item) => item.id === message.id);
      if (index >= 0) state.messages[index] = updated;
      state.dirty = false;
      renderMessages();
      toast(t("message_saved"));
    } catch (error) {
      if (String(error.message).includes("modified")) {
        toast(t("conflict"), true);
        await loadConversationMessages(state.conversationId);
      } else {
        toast(String(error.message), true);
      }
    }
  });
}

async function showHistory(message) {
  const data = await api(
    `/conversations/${state.conversationId}/messages/${message.id}/revisions`
  );
  const box = $("#history-body");
  box.innerHTML = "";
  const current = document.createElement("div");
  current.className = "card history-card";
  current.innerHTML =
    `<div class="history-meta">${escapeHtml(message.role)} · revision ${message.revision || 1} · ${escapeHtml(t("edited"))}</div>` +
    `<pre>${formatContent(data.message.content)}</pre>`;
  box.appendChild(current);

  if (!data.revisions.length) {
    const empty = document.createElement("div");
    empty.className = "card muted";
    empty.textContent = t("history_empty");
    box.appendChild(empty);
  }

  for (const revision of data.revisions) {
    const card = document.createElement("div");
    card.className = "card history-card";
    card.innerHTML =
      `<div class="history-meta">${escapeHtml(revision.role)} · revision ${revision.revision} · ${escapeHtml(revision.edited_at || "")}` +
      (revision.edited_by ? ` · ${escapeHtml(revision.edited_by)}` : "") +
      (revision.reason ? ` · ${escapeHtml(revision.reason)}` : "") +
      `</div><pre>${formatContent(revision.content)}</pre>`;
    const restore = document.createElement("button");
    restore.className = "btn small primary";
    restore.textContent = t("restore_revision");
    restore.addEventListener("click", async () => {
      if (!confirm(t("restore_revision"))) return;
      try {
        const updated = await api(
          `/conversations/${state.conversationId}/messages/${message.id}`,
          {
            method: "PUT",
            body: JSON.stringify({
              role: revision.role,
              content: revision.content,
              edited_by: "web",
              reason: `restore revision ${revision.revision}`,
              expected_revision: message.revision || 1,
            }),
          }
        );
        const index = state.messages.findIndex((item) => item.id === message.id);
        if (index >= 0) state.messages[index] = updated;
        $("#history-overlay").classList.add("hidden");
        renderMessages();
        toast(t("message_saved"));
      } catch (error) {
        toast(
          String(error.message).includes("modified") ? t("conflict") : String(error.message),
          true
        );
      }
    });
    card.appendChild(restore);
    box.appendChild(card);
  }

  $("#history-overlay").classList.remove("hidden");
}

async function loadEarlierMessages() {
  if (!state.messageHasMore || !state.messages.length) return;
  const oldest = state.messages[0].id;
  await loadConversationMessages(state.conversationId, {
    beforeId: oldest,
    includeDeleted: state.includeDeleted,
  });
}

async function searchBranch() {
  const query = $("#branch-search-input").value.trim();
  const box = $("#branch-search-results");
  if (!query) {
    box.classList.add("hidden");
    return;
  }
  const data = await api(
    `/memories/search?q=${encodeURIComponent(query)}` +
      `&include_messages=true&project_id=${state.projectId}` +
      `&conversation_id=${state.conversationId}&limit=20`
  );
  box.innerHTML = "";
  if (!data.messages.length) {
    box.innerHTML = `<div class="card muted">${escapeHtml(t("branch_search_empty"))}</div>`;
  } else {
    for (const hit of data.messages) {
      const card = document.createElement("div");
      card.className = "card branch-hit";
      card.innerHTML =
        `<div class="history-meta">${escapeHtml(hit.role)} · #${hit.id}</div>` +
        `<div>${formatContent(String(hit.content).slice(0, 260))}</div>`;
      card.addEventListener("click", () => jumpToMessage(hit.id));
      box.appendChild(card);
    }
  }
  box.classList.remove("hidden");
}

async function jumpToMessage(messageId) {
  const data = await api(
    `/conversations/${state.conversationId}?limit=100&include_deleted=true&before_id=${messageId + 1}`
  );
  state.messages = data.messages;
  state.messageTotal = data.total;
  state.messageHasMore = data.has_more;
  state.messageBeforeId = data.next_before_id;
  $("#branch-search-results").classList.add("hidden");
  renderMessages();
  const node = document.getElementById("msg-" + messageId);
  if (node) {
    node.scrollIntoView({ block: "center" });
    node.classList.add("flash");
    setTimeout(() => node.classList.remove("flash"), 2000);
  }
}

async function backupNow() {
  try {
    const result = await api("/backup", { method: "POST" });
    toast(t("backup_done", { path: result.path }));
  } catch (error) {
    toast(t("backup_failed") + ": " + error.message, true);
  }
}

async function sendMessage() {
  const input = $("#message-input");
  const content = input.value.trim();
  if (!content || !state.conversationId) return;
  await guard(async () => {
    await api(`/conversations/${state.conversationId}/messages`, {
      method: "POST",
      body: JSON.stringify({ role: $("#message-role").value, content }),
    });
    input.value = "";
    await loadConversationMessages(state.conversationId);
    await loadConversations();
  }, t("message_saved"));
}

function renameConversation() {
  if (!state.conversationId) return;
  const current = $("#conversation-title").textContent;
  openEdit({
    title: t("rename_conversation"),
    fields: [{ name: "title", label: t("rename_conversation"), value: current }],
    onSave: async (values) => {
      const title = values.title.trim();
      if (!title) return false;
      await api(`/conversations/${state.conversationId}`, {
        method: "PUT",
        body: JSON.stringify({ title }),
      });
      $("#conversation-title").textContent = title;
      await loadConversations();
      toast(t("conversation_updated"));
      return true;
    },
  });
}

async function deleteConversation() {
  if (!state.conversationId) return;
  if (!confirm(t("confirm_delete_conversation"))) return;
  const conversationId = state.conversationId;
  const ok = await guard(async () => {
    await api(`/conversations/${conversationId}`, { method: "DELETE" });
    return true;
  });
  if (!ok) return;
  toast(t("conversation_deleted"));
  closeConversation();
  await loadConversations();
}

function closeConversation() {
  if (state.dirty && !confirm(t("unsaved_changes"))) return;
  state.conversationId = null;
  state.dirty = false;
  $("#conversation-view").classList.add("hidden");
  $("#conversation-list").classList.remove("hidden");
}

async function createConversation() {
  if (!state.projectId) return;
  const title = prompt(t("prompt_conversation"));
  if (!title || !title.trim()) return;
  await guard(async () => {
    await api("/conversations", {
      method: "POST",
      body: JSON.stringify({ project_id: state.projectId, title: title.trim(), source: "ui" }),
    });
    await loadConversations();
  }, t("conversation_created"));
}

/* ------------------------------------------------------------------ */
/* triggers                                                            */
/* ------------------------------------------------------------------ */

function triggerExample() {
  return state.lang === "ru"
    ? "Новый проект: Дом\nЗапомни: Розетки на кухне на высоте 110 см\nРешение: Кабель ВВГнг-LS 3x2.5\nОграничение: Не штробить несущие стены"
    : "New project: Workshop\nRemember: The bench is 2.4 m long\nDecision: Use birch plywood for the top\nConstraint: Do not cut load-bearing beams";
}

function renderTriggerReport(data, applied) {
  const box = $("#triggers-result");
  box.innerHTML = "";
  if (!data.actions || !data.actions.length) {
    box.innerHTML = `<div class="card muted">${escapeHtml(t("triggers_none"))}</div>`;
    return;
  }

  const head = document.createElement("div");
  head.className = "card muted";
  head.textContent = t("triggers_actions", { n: data.actions.length });
  box.appendChild(head);

  if (applied) {
    for (const project of data.projects || []) {
      const card = document.createElement("div");
      card.className = "card";
      card.innerHTML =
        `<span class="chip">${escapeHtml(t("projects"))}</span> ` +
        `<b>${escapeHtml(project.name)}</b> — ` +
        `<span class="${project.created ? "trigger-ok" : "trigger-dup"}">${escapeHtml(
          project.created ? t("trigger_project_created") : t("trigger_project_existing")
        )}</span>`;
      box.appendChild(card);
    }
    for (const memory of data.memories || []) {
      const cls =
        memory.status === "created"
          ? "trigger-ok"
          : memory.status === "duplicate"
            ? "trigger-dup"
            : "trigger-skip";
      const label =
        memory.status === "created"
          ? t("trigger_created")
          : memory.status === "duplicate"
            ? t("trigger_duplicate")
            : t("trigger_skipped");
      const card = document.createElement("div");
      card.className = "card";
      card.innerHTML =
        `<div class="trigger-line"><span class="${cls}">${escapeHtml(label)}</span>` +
        `<span class="chip ${escapeHtml(memory.type || "fact")}">${escapeHtml(t("type_" + (memory.type || "fact")))}</span></div>` +
        `<div class="content-text">${escapeHtml(memory.content)}</div>`;
      box.appendChild(card);
    }
    return;
  }

  for (const project of data.projects || []) {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `<span class="chip">${escapeHtml(t("projects"))}</span> <b>${escapeHtml(project)}</b>`;
    box.appendChild(card);
  }
  for (const memory of data.memories || []) {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML =
      `<div class="trigger-line"><span class="trigger-ok">${escapeHtml(t("trigger_created"))}</span>` +
      `<span class="chip ${escapeHtml(memory.type)}">${escapeHtml(t("type_" + memory.type))}</span></div>` +
      `<div class="content-text">${escapeHtml(memory.content)}</div>`;
    box.appendChild(card);
  }
}

async function triggerRequest(apply) {
  const text = $("#triggers-text").value.trim();
  if (!text) return;
  const data = await guard(async () =>
    api(apply ? "/triggers/apply" : "/triggers/preview", {
      method: "POST",
      body: JSON.stringify({ text, project_id: state.projectId }),
    })
  );
  if (!data) return;
  renderTriggerReport(data, apply);
  if (apply) {
    await loadProjects();
    if (state.projectId) {
      await loadContext();
      await loadConversations();
    }
  }
}

/* ------------------------------------------------------------------ */
/* search                                                              */
/* ------------------------------------------------------------------ */

function switchTab(name) {
  state.tab = name;
  for (const tab of $$(".tab")) tab.classList.toggle("is-active", tab.dataset.tab === name);
  for (const panel of $$(".tab-panel")) {
    panel.classList.toggle("hidden", panel.id !== "tab-" + name);
  }
}

async function runSearch(event) {
  event.preventDefault();
  const query = $("#search-input").value.trim();
  if (!query) return;
  switchTab("search");
  $("#search-status").textContent = t("search_searching");
  $("#search-results").innerHTML = "";
  await guard(async () => {
    const data = await api(
      "/memories/search?include_messages=true&limit=50&q=" + encodeURIComponent(query)
    );
    const memories = data.memories || [];
    const messages = data.messages || [];
    $("#search-status").textContent = t("search_status", {
      q: query,
      m: memories.length,
      c: messages.length,
      mode: data.search_mode || "—",
    });
    const box = $("#search-results");
    for (const memory of memories) box.appendChild(memoryCard(memory));
    for (const message of messages) {
      const card = document.createElement("article");
      card.className = "card";
      card.innerHTML =
        `<div class="meta"><span class="chip">${escapeHtml(message.role)}</span>` +
        `<span>#${message.conversation_id}</span></div>` +
        `<div class="content-text" style="margin-top:8px">${formatContent(message.content)}</div>`;
      box.appendChild(card);
    }
    if (!memories.length && !messages.length) {
      box.innerHTML = `<div class="card muted">${escapeHtml(t("search_empty"))}</div>`;
    }

    const triggerPattern =
      /^(?:новый проект|проект|запомни|запиши|решение|ограничение|предпочтение|факт|цель|конфигурация|new project|project|remember|note|decision|constraint|preference|fact|goal|config)\s*[:\-—]/i;
    if (triggerPattern.test(query)) {
      const hint = document.createElement("article");
      hint.className = "card";
      hint.innerHTML =
        `<div class="muted">${escapeHtml(t("trigger_search_hint"))}</div>` +
        `<div class="actions"><button class="btn small primary" id="apply-search-trigger" type="button">${escapeHtml(t("triggers_apply"))}</button></div>`;
      box.prepend(hint);
      $("#apply-search-trigger").addEventListener("click", () =>
        guard(async () => {
          const result = await api("/triggers/apply", {
            method: "POST",
            body: JSON.stringify({ text: query, project_id: state.projectId }),
          });
          await loadProjects();
          if (state.projectId) {
            await loadContext();
            await loadConversations();
          }
          toast(
            t("trigger_search_applied", {
              p: (result.projects || []).length,
              m: (result.memories || []).length,
            })
          );
        })
      );
    }
  });
}

/* ------------------------------------------------------------------ */
/* wiring                                                              */
/* ------------------------------------------------------------------ */

function wire() {
  $("#new-project-btn").addEventListener("click", () => guard(createProject));
  $("#new-conversation-btn").addEventListener("click", () => guard(createConversation));
  $("#conversation-back").addEventListener("click", closeConversation);
  $("#memory-form").addEventListener("submit", submitMemory);
  $("#search-form").addEventListener("submit", runSearch);
  $("#settings-btn").addEventListener("click", () => openSettings(false));
  $("#agent-badge").addEventListener("click", () => openSettings(false));
  $("#settings-close").addEventListener("click", closeSettings);
  $("#settings-save").addEventListener("click", () => guard(saveSettings));
  $("#settings-overlay").addEventListener("click", (event) => {
    if (event.target === $("#settings-overlay")) closeSettings();
  });
  $("#set-agent").addEventListener("change", () => {
    renderMcp();
  });
  $("#mcp-copy").addEventListener("click", copyMcp);

  $("#ext-open").addEventListener("click", openExtension);
  $("#ext-close").addEventListener("click", closeExtension);
  $("#ext-save").addEventListener("click", () => guard(saveExtension));
  $("#ext-overlay").addEventListener("click", (event) => {
    if (event.target === $("#ext-overlay")) closeExtension();
  });

  $("#edit-save").addEventListener("click", () => guard(saveEdit));
  $("#edit-cancel").addEventListener("click", closeEdit);
  $("#edit-overlay").addEventListener("click", (event) => {
    if (event.target === $("#edit-overlay")) closeEdit();
  });

  $("#message-send").addEventListener("click", sendMessage);
  $("#backup-btn").addEventListener("click", backupNow);
  $("#export-project-btn").addEventListener("click", () => {
    if (state.projectId) {
      window.open(`/projects/${state.projectId}/export.json`, "_blank");
    }
  });
  $("#load-earlier").addEventListener("click", () => guard(loadEarlierMessages));
  $("#branch-search-form").addEventListener("submit", (event) => {
    event.preventDefault();
    guard(searchBranch);
  });
  $("#show-deleted").addEventListener("change", (event) => {
    state.includeDeleted = event.target.checked;
    if (state.conversationId) {
      guard(() => loadConversationMessages(state.conversationId, {
        includeDeleted: state.includeDeleted,
      }));
    }
  });
  $("#hide-tools").addEventListener("change", (event) => {
    state.hideTools = event.target.checked;
    $("#messages").classList.toggle("hide-tools", state.hideTools);
  });
  $("#history-close").addEventListener("click", () => {
    $("#history-overlay").classList.add("hidden");
  });
  $("#history-overlay").addEventListener("click", (event) => {
    if (event.target === $("#history-overlay")) {
      $("#history-overlay").classList.add("hidden");
    }
  });
  $("#message-input").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      sendMessage();
    }
  });
  $("#conversation-rename").addEventListener("click", renameConversation);
  $("#conversation-delete").addEventListener("click", deleteConversation);

  $("#add-memory-toggle").addEventListener("click", () => {
    const form = $("#memory-form");
    form.classList.toggle("hidden");
    if (!form.classList.contains("hidden")) $("#memory-content").focus();
  });
  $("#memory-cancel").addEventListener("click", () => $("#memory-form").classList.add("hidden"));

  for (const tab of $$(".tab")) {
    tab.addEventListener("click", () => {
      switchTab(tab.dataset.tab);
      if (tab.dataset.tab === "conversations") closeConversation();
      if (tab.dataset.tab === "triggers" && !$("#triggers-text").value) {
        $("#triggers-text").value = triggerExample();
      }
    });
  }

  $("#triggers-preview-btn").addEventListener("click", () => triggerRequest(false));
  $("#triggers-apply-btn").addEventListener("click", () => triggerRequest(true));

  $("#refresh-btn").addEventListener("click", () =>
    guard(async () => {
      await loadHealth();
      await loadProjects();
      if (state.projectId) {
        await loadContext();
        await loadConversations();
      }
      toast(t("updated"));
    })
  );
}

window.addEventListener("beforeunload", (event) => {
  if (state.dirty) {
    event.preventDefault();
    event.returnValue = "";
  }
});

async function boot() {
  wire();
  await loadHealth();
  await guard(async () => {
    await loadSettings();
    await loadProjects();
  });
  setInterval(loadHealth, 30000);
}

document.addEventListener("DOMContentLoaded", boot);
