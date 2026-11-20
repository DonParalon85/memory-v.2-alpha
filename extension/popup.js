"use strict";

const ext = typeof browser !== "undefined" ? browser : chrome;

const DEFAULTS = {
  api: "http://127.0.0.1:8002",
  token: "",
  projects: [],
  defaultProjectId: null,
};

const field = (id) => document.getElementById(id);
const status = field("status");
let page = { title: "", url: "", selection: "", text: "" };

async function config() {
  const stored = await ext.storage.local.get(DEFAULTS);
  return { ...DEFAULTS, ...stored };
}

async function loadProjects(settings) {
  const select = field("project");
  select.innerHTML = "";

  const cached = settings.projects || [];
  for (const project of cached) {
    const option = document.createElement("option");
    option.value = String(project.id);
    option.textContent = project.name;
    select.appendChild(option);
  }

  const newOption = document.createElement("option");
  newOption.value = "__new__";
  newOption.textContent = "+ новый проект…";
  select.appendChild(newOption);

  if (settings.defaultProjectId) {
    select.value = String(settings.defaultProjectId);
  } else if (cached.length) {
    select.value = String(cached[0].id);
  } else {
    select.value = "__new__";
  }
  toggleNewName();
}

function toggleNewName() {
  const isNew = field("project").value === "__new__";
  field("new-name-row").classList.toggle("hidden", !isNew);
}

async function init() {
  const settings = await config();
  await loadProjects(settings);

  const tabs = await ext.tabs.query({ active: true, currentWindow: true });
  const tab = tabs[0];
  if (tab) {
    page.title = tab.title || "";
    page.url = tab.url || "";
    field("page-title").textContent = page.title;
  }

  try {
    const [result] = await ext.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => ({
        selection: String(window.getSelection ? window.getSelection() : ""),
        text: document.body ? document.body.innerText.slice(0, 20000) : "",
      }),
    });
    page.selection = (result.result && result.result.selection) || "";
    page.text = (result.result && result.result.text) || "";
    field("text").value = page.selection;
  } catch (error) {
    /* restricted page: leave textarea empty */
  }
}

async function save() {
  const text = field("text").value.trim();
  if (!text) {
    status.textContent = "Нет текста для сохранения.";
    status.className = "status error";
    return;
  }

  const settings = await config();
  const payload = {
    text,
    title: page.title || null,
    url: page.url || null,
  };

  if (field("project").value === "__new__") {
    const name = field("new-name").value.trim();
    if (!name) {
      status.textContent = "Укажите название нового проекта.";
      status.className = "status error";
      return;
    }
    payload.project_name = name;
  } else {
    payload.project_id = Number(field("project").value);
  }

  status.textContent = "Сохраняю…";
  status.className = "status";

  try {
    const response = await fetch(settings.api.replace(/\/+$/, "") + "/capture", {
      method: "POST",
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        ...(settings.token ? { Authorization: "Bearer " + settings.token } : {}),
      },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail ? JSON.stringify(data.detail) : String(response.status));
    }
    const result = await response.json();
    status.textContent =
      result.status === "duplicate" ? "Такая запись уже есть" : "Сохранено";
    status.className = "status ok";
  } catch (error) {
    status.textContent = "Ошибка: " + error.message;
    status.className = "status error";
  }
}

field("project").addEventListener("change", toggleNewName);
field("selection").addEventListener("click", () => {
  field("text").value = page.selection || "";
});
field("page").addEventListener("click", () => {
  field("text").value = page.text || "";
});
field("save").addEventListener("click", save);

init();
