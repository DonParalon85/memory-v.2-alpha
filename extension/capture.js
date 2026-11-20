"use strict";

const ext = typeof browser !== "undefined" ? browser : chrome;

const DEFAULTS = { api: "http://127.0.0.1:8002", token: "" };

const params = new URLSearchParams(location.search);
const field = (id) => document.getElementById(id);
const status = field("status");

field("project-name").value = params.get("project") || "";
field("title").value = params.get("pageTitle") || "";
field("url").value = params.get("pageUrl") || "";
field("text").value = params.get("text") || "";

async function config() {
  const stored = await ext.storage.local.get(DEFAULTS);
  return { ...DEFAULTS, ...stored };
}

async function save() {
  const projectName = field("project-name").value.trim();
  const text = field("text").value.trim();
  if (!projectName) {
    status.textContent = "Укажите название проекта.";
    status.className = "status error";
    return;
  }
  if (!text) {
    status.textContent = "Нет текста для сохранения.";
    status.className = "status error";
    return;
  }

  const settings = await config();
  status.textContent = "Сохраняю…";
  status.className = "status";

  try {
    const response = await fetch(settings.api.replace(/\/+$/, "") + "/capture", {
      method: "POST",
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        ...(settings.token ? { Authorization: "Bearer " + settings.token } : {}),
      },
      body: JSON.stringify({
        project_name: projectName,
        text,
        title: field("title").value.trim() || null,
        url: field("url").value.trim() || null,
      }),
    });

    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail ? JSON.stringify(data.detail) : String(response.status));
    }

    const result = await response.json();
    const memory = result.memory || {};
    status.textContent =
      (result.status === "duplicate" ? "Такая запись уже есть" : "Сохранено") +
      (memory.project_id ? " · проект #" + memory.project_id : "");
    status.className = "status ok";

    const open = field("open");
    open.hidden = false;
    open.onclick = () => {
      ext.tabs.create({ url: settings.api.replace(/\/+$/, "") + "/ui/" });
    };
  } catch (error) {
    status.textContent = "Ошибка: " + error.message;
    status.className = "status error";
  }
}

field("save").addEventListener("click", save);
