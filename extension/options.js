"use strict";

const ext = typeof browser !== "undefined" ? browser : chrome;

const DEFAULTS = { api: "http://127.0.0.1:8002", token: "", projects: [], defaultProjectId: null };

const field = (id) => document.getElementById(id);
const status = field("status");

function headers(token) {
  return {
    "Content-Type": "application/json; charset=utf-8",
    ...(token ? { Authorization: "Bearer " + token } : {}),
  };
}

async function fetchProjects(api, token) {
  try {
    const response = await fetch(api.replace(/\/+$/, "") + "/projects", {
      headers: headers(token),
    });
    if (!response.ok) return [];
    const data = await response.json();
    return data.projects || [];
  } catch (error) {
    return [];
  }
}

async function populate(api, token, selected) {
  const select = field("default-project");
  select.innerHTML = "";

  const none = document.createElement("option");
  none.value = "";
  none.textContent = "— не выбран —";
  select.appendChild(none);

  const projects = await fetchProjects(api, token);
  for (const project of projects) {
    const option = document.createElement("option");
    option.value = String(project.id);
    option.textContent = project.name;
    select.appendChild(option);
  }

  select.value = selected ? String(selected) : "";
  return projects;
}

async function load() {
  const stored = await ext.storage.local.get(DEFAULTS);
  field("api").value = stored.api || DEFAULTS.api;
  field("token").value = stored.token || "";

  const projects = await populate(stored.api, stored.token, stored.defaultProjectId);
  await ext.storage.local.set({ projects });
  field("projects").textContent = "Проектов: " + projects.length;
}

async function test() {
  const api = field("api").value.trim();
  const token = field("token").value.trim();
  status.textContent = "Проверяю…";
  status.className = "status";

  try {
    const health = await fetch(api.replace(/\/+$/, "") + "/health", {
      headers: headers(token),
    });
    if (!health.ok) throw new Error("HTTP " + health.status);
    const data = await health.json();
    const projects = await populate(api, token, field("default-project").value);
    status.textContent = "Связь есть · " + data.status + " · проектов: " + projects.length;
    status.className = "status ok";
  } catch (error) {
    status.textContent = "Нет связи: " + error.message;
    status.className = "status error";
  }
}

async function save() {
  const api = field("api").value.trim().replace(/\/+$/, "");
  const token = field("token").value.trim();
  if (!api) {
    status.textContent = "Укажите адрес API.";
    status.className = "status error";
    return;
  }

  const defaultProjectId = field("default-project").value
    ? Number(field("default-project").value)
    : null;

  const projects = await populate(api, token, defaultProjectId);
  await ext.storage.local.set({ api, token, defaultProjectId, projects });
  field("projects").textContent = "Проектов: " + projects.length;
  status.textContent = "Сохранено. Меню и команда mem обновятся автоматически.";
  status.className = "status ok";
}

field("save").addEventListener("click", save);
field("test").addEventListener("click", test);
load();
