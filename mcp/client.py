"""Small standard-library client for the Memory v2 REST API."""

import json
import os
import urllib.error
import urllib.parse
import urllib.request


class MemoryError(RuntimeError):
    """Raised when the Memory API returns an error."""


class MemoryClient:
    def __init__(self, api=None, token=None, timeout=30):
        self.api = (api or os.environ.get("MEMORY_API", "http://127.0.0.1:8002")).rstrip("/")
        if token is None:
            token = os.environ.get("MEMORY_API_TOKEN", "")
        self.token = token.strip()
        self.timeout = timeout

    def _request(self, method, path, payload=None):
        body = None
        headers = {}
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if self.token:
            headers["Authorization"] = "Bearer " + self.token

        request = urllib.request.Request(self.api + path, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                text = response.read().decode("utf-8")
                return json.loads(text) if text else {}
        except urllib.error.HTTPError as error:
            text = error.read().decode("utf-8", "replace")
            raise MemoryError("HTTP %s: %s" % (error.code, text[:800])) from error
        except urllib.error.URLError as error:
            raise MemoryError("cannot reach Memory API at %s: %s" % (self.api, error)) from error

    def health(self):
        return self._request("GET", "/health")

    def list_projects(self):
        return self._request("GET", "/projects")

    def create_project(self, name, description=None):
        payload = {"name": name}
        if description:
            payload["description"] = description
        return self._request("POST", "/projects", payload)

    def project_context(self, project_id):
        return self._request("GET", "/projects/%s/context" % int(project_id))

    def search(self, query, project_id=None, include_messages=True, limit=10, status=None):
        params = {
            "q": query,
            "limit": str(max(1, min(int(limit), 100))),
            "include_messages": "true" if include_messages else "false",
        }
        if project_id is not None:
            params["project_id"] = str(int(project_id))
        if status:
            params["status"] = status
        return self._request("GET", "/memories/search?" + urllib.parse.urlencode(params))

    def archive(self, project_id, title, messages, external_id=None, source="mcp"):
        payload = {
            "project_id": int(project_id),
            "title": title,
            "source": source,
            "messages": messages,
        }
        if external_id:
            payload["external_id"] = external_id
        return self._request("POST", "/conversations/archive", payload)

    def upsert(self, project_id, memory_type, content, source="mcp", importance=5, confidence=10):
        return self._request(
            "POST",
            "/memories/upsert",
            {
                "project_id": int(project_id),
                "type": memory_type,
                "content": content,
                "source": source,
                "importance": int(importance),
                "confidence": int(confidence),
            },
        )

    def get_memory(self, memory_id):
        return self._request("GET", "/memories/%s" % int(memory_id))

    def list_memories(self, project_id=None, memory_type=None, status=None, limit=20):
        params = {"limit": str(max(1, min(int(limit), 100)))}
        if project_id is not None:
            params["project_id"] = str(int(project_id))
        if memory_type:
            params["type"] = memory_type
        if status:
            params["status"] = status
        return self._request("GET", "/memories?" + urllib.parse.urlencode(params))

    def deprecate(self, memory_id, superseded_by=None):
        payload = {}
        if superseded_by is not None:
            payload["superseded_by"] = int(superseded_by)
        return self._request("POST", "/memories/%s/deprecate" % int(memory_id), payload)
