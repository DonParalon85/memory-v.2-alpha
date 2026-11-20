"use strict";

const ext = typeof browser !== "undefined" ? browser : chrome;

const DEFAULTS = {
  api: "http://127.0.0.1:8002",
  token: "",
  projects: [],
  defaultProjectId: null,
};

async function config() {
  const stored = await ext.storage.local.get(DEFAULTS);
  return { ...DEFAULTS, ...stored };
}

function headers(token) {
  const result = { "Content-Type": "application/json; charset=utf-8" };
  if (token) result.Authorization = "Bearer " + token;
  return result;
}

async function apiFetch(path, options) {
  const settings = await config();
  const base = settings.api.replace(/\/+$/, "");
  const response = await fetch(base + path, {
    ...options,
    headers: { ...headers(settings.token), ...((options && options.headers) || {}) },
  });
  if (!response.ok) {
    let detail = response.status;
    try {
      const data = await response.json();
      detail = data.detail || detail;
    } catch (error) {
      /* ignore */
    }
    throw new Error(String(detail));
  }
  return response.json();
}

function badge(text) {
  ext.action.setBadgeBackgroundColor({ color: text === "!" ? "#ef5f68" : "#35c48a" });
  ext.action.setBadgeText({ text });
  setTimeout(() => ext.action.setBadgeText({ text: "" }), 2500);
}

function buildMenus(projects) {
  const createMenus = () => {
    ext.contextMenus.create({
      id: "memory-v2",
      title: "Memory v2.0",
      contexts: ["selection"],
    });
    ext.contextMenus.create({
      id: "memory-create",
      parentId: "memory-v2",
      title: "Сохранить в новый проект…",
      contexts: ["selection"],
    });
    if (projects.length) {
      ext.contextMenus.create({
        id: "memory-sep",
        parentId: "memory-v2",
        type: "separator",
        contexts: ["selection"],
      });
      for (const project of projects) {
        ext.contextMenus.create({
          id: "memory-project-" + project.id,
          parentId: "memory-v2",
          title: project.name,
          contexts: ["selection"],
        });
      }
    }
    ext.contextMenus.create({
      id: "memory-sep-2",
      parentId: "memory-v2",
      type: "separator",
      contexts: ["selection"],
    });
    ext.contextMenus.create({
      id: "memory-refresh",
      parentId: "memory-v2",
      title: "Обновить список проектов",
      contexts: ["selection"],
    });
    ext.contextMenus.create({
      id: "memory-options",
      parentId: "memory-v2",
      title: "Настройки…",
      contexts: ["selection"],
    });
  };
  if (typeof browser !== "undefined") {
    browser.contextMenus.removeAll().then(createMenus, createMenus);
  } else {
    ext.contextMenus.removeAll(createMenus);
  }
}

async function refreshProjects() {
  try {
    const data = await apiFetch("/projects");
    const projects = (data.projects || []).slice(0, 25).map((project) => ({
      id: project.id,
      name: project.name,
    }));
    await ext.storage.local.set({ projects });
    buildMenus(projects);
  } catch (error) {
    const settings = await config();
    buildMenus(settings.projects || []);
  }
}

ext.runtime.onInstalled.addListener(() => {
  ext.alarms.create("memory-refresh", { periodInMinutes: 1 });
  refreshProjects();
});

ext.runtime.onStartup.addListener(() => {
  ext.alarms.create("memory-refresh", { periodInMinutes: 1 });
  refreshProjects();
});

ext.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "memory-refresh") refreshProjects();
});

ext.storage.onChanged.addListener(() => refreshProjects());

ext.contextMenus.onClicked.addListener(async (info, tab) => {
  const text = (info.selectionText || "").trim();
  if (!text) return;

  const item = String(info.menuItemId);

  if (item === "memory-options") {
    ext.runtime.openOptionsPage();
    return;
  }
  if (item === "memory-refresh") {
    refreshProjects();
    return;
  }
  if (item === "memory-create") {
    const params = new URLSearchParams({
      mode: "new",
      text,
      pageUrl: (tab && tab.url) || "",
      pageTitle: (tab && tab.title) || "",
    });
    ext.tabs.create({ url: ext.runtime.getURL("capture.html?" + params.toString()) });
    return;
  }
  if (item.startsWith("memory-project-")) {
    const projectId = Number(item.split("-").pop());
    try {
      const result = await apiFetch("/capture", {
        method: "POST",
        body: JSON.stringify({
          project_id: projectId,
          text,
          title: (tab && tab.title) || null,
          url: (tab && tab.url) || null,
        }),
      });
      badge(result.status === "created" ? "✓" : "=");
    } catch (error) {
      badge("!");
    }
  }
});

/* ------------------------------------------------------------------ */
/* omnibox: mem <text>                                                */
/* ------------------------------------------------------------------ */

function escapeXml(value) {
  return String(value).replace(/[<>&'"]/g, (char) => ({
    "<": "&lt;",
    ">": "&gt;",
    "&": "&amp;",
    "'": "&apos;",
    '"': "&quot;",
  })[char]);
}

function parseCommand(raw) {
  const patterns = [
    /^(?:сохрани|save)\s+(?:это\s+)?(?:в\s+)?проект\s+([^:]{1,60}):\s*([\s\S]+)$/i,
    /^проект\s+([^:]{1,60}):\s*([\s\S]+)$/i,
    /^project\s+([^:]{1,60}):\s*([\s\S]+)$/i,
  ];
  for (const pattern of patterns) {
    const match = raw.match(pattern);
    if (match) return { projectName: match[1].trim(), text: match[2].trim(), usePage: false };
  }

  const pagePattern =
    /^(?:сохрани|save)\s+(?:(?:это(?:т)?|this)\s+)?(?:диалог|разговор|страниц[уы]|page|dialog)?\s*(?:в\s+|to\s+)?(?:проект|project)\s+(.{1,60})$/i;
  const pageMatch = raw.match(pagePattern);
  if (pageMatch) {
    return { projectName: pageMatch[1].trim(), text: "", usePage: true };
  }

  return null;
}

async function saveCapture(payload) {
  return apiFetch("/capture", { method: "POST", body: JSON.stringify(payload) });
}

async function defaultProjectId() {
  const settings = await config();
  if (settings.defaultProjectId) return settings.defaultProjectId;
  if (settings.projects && settings.projects.length) return settings.projects[0].id;
  return null;
}

async function activeTab() {
  const tabs = await ext.tabs.query({ active: true, currentWindow: true });
  return tabs[0] || {};
}

const OMNIBOX_HINT =
  "Memory v2.0 → «проект Имя: текст» или «сохрани этот диалог в проект Имя»";

ext.omnibox.setDefaultSuggestion({ description: OMNIBOX_HINT });

function omniboxSuggestions(query, projects) {
  const text = String(query || "").trim().toLowerCase();
  const result = [];

  function add(content, description) {
    if (!result.some((item) => item.content === content)) {
      result.push({ content, description });
    }
  }

  if (!text || "проект".startsWith(text) || "project".startsWith(text)) {
    add("проект ", "Проект <Имя>: текст — сохранить текст");
  }
  if (!text || "сохрани".startsWith(text) || "save".startsWith(text)) {
    add("сохрани этот диалог в проект ", "Сохранить страницу или диалог в проект <Имя>");
  }
  if (!text || "https://".startsWith(text)) {
    add("https://", "URL — сохранить текущую страницу со ссылкой");
  }

  for (const project of projects || []) {
    if (!text || project.name.toLowerCase().includes(text)) {
      add("проект " + project.name + ": ", "Проект: " + escapeXml(project.name));
    }
  }

  return result.slice(0, 8);
}

ext.omnibox.onInputChanged.addListener(async (text, suggest) => {
  ext.omnibox.setDefaultSuggestion({ description: OMNIBOX_HINT });
  const settings = await config();
  suggest(omniboxSuggestions(text, settings.projects || []));
});

ext.omnibox.onInputEntered.addListener(async (text) => {
  const raw = (text || "").trim();
  if (!raw) return;

  try {
    const command = parseCommand(raw);
    if (command) {
      let text = command.text;
      let title = null;
      let url = null;
      const tab = await activeTab();

      if (command.usePage) {
        title = tab.title || null;
        url = tab.url || null;
        text = tab.title || tab.url || "";
        try {
          const [result] = await ext.scripting.executeScript({
            target: { tabId: tab.id },
            func: () => (document.body ? document.body.innerText.slice(0, 20000) : ""),
          });
          if (result && result.result) text = result.result;
        } catch (error) {
          /* no activeTab permission: save at least the title/url */
        }
      }

      const result = await saveCapture({
        project_name: command.projectName,
        text,
        title,
        url,
      });
      badge(result.status === "created" ? "✓" : "=");
      return;
    }

    const tab = await activeTab();

    if (/^https?:\/\//i.test(raw)) {
      const projectId = await defaultProjectId();
      if (!projectId) {
        badge("!");
        ext.runtime.openOptionsPage();
        return;
      }
      const result = await saveCapture({
        project_id: projectId,
        text: tab.title || raw,
        title: tab.title || null,
        url: raw,
      });
      badge(result.status === "created" ? "✓" : "=");
      return;
    }

    const projectId = await defaultProjectId();
    if (!projectId) {
      badge("!");
      ext.runtime.openOptionsPage();
      return;
    }
    const result = await saveCapture({
      project_id: projectId,
      text: raw,
      title: tab.title || null,
      url: tab.url || null,
    });
    badge(result.status === "created" ? "✓" : "=");
  } catch (error) {
    badge("!");
  }
});

// Expose a couple of pure helpers for diagnostics / manual checks in DevTools.
self.parseCommand = parseCommand;
self.saveCapture = saveCapture;
self.omniboxSuggestions = omniboxSuggestions;
