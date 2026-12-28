from __future__ import annotations

import time

import httpx


class GitHubClient:
    """Least-privilege GitHub REST API client for metadata, forks, repos & pull request creation."""

    BASE_URL = "https://api.github.com"

    def __init__(self, token: str | None) -> None:
        self.token = token

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def get_authenticated_user(self) -> dict:
        if not self.token:
            raise ValueError("GitHub token is required to identify the authenticated user.")
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(f"{self.BASE_URL}/user", headers=self._headers())
            resp.raise_for_status()
            return resp.json()

    def get_repository(self, full_name: str) -> dict:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(f"{self.BASE_URL}/repos/{full_name}", headers=self._headers())
            resp.raise_for_status()
            return resp.json()

    def try_get_repository(self, full_name: str) -> dict | None:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(f"{self.BASE_URL}/repos/{full_name}", headers=self._headers())
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return resp.json()

    def fork_repository(self, full_name: str) -> dict:
        if not self.token:
            raise ValueError("GitHub token is required to fork a repository.")
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                f"{self.BASE_URL}/repos/{full_name}/forks",
                headers=self._headers(),
                json={"default_branch_only": False},
            )
            resp.raise_for_status()
            return resp.json()

    def create_repository(self, name: str, *, private: bool = True, description: str = "") -> dict:
        if not self.token:
            raise ValueError("GitHub token is required to create a repository.")
        payload = {
            "name": name,
            "private": private,
            "description": description,
            "auto_init": False,
        }
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                f"{self.BASE_URL}/user/repos",
                headers=self._headers(),
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    def wait_for_repository(self, full_name: str, timeout_seconds: int = 30) -> dict:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            data = self.try_get_repository(full_name)
            if data is not None:
                return data
            time.sleep(2.0)
        raise TimeoutError(f"Timed out waiting for GitHub repository '{full_name}' to become ready.")

    def list_branches(self, full_name: str) -> list[str]:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(f"{self.BASE_URL}/repos/{full_name}/branches", headers=self._headers())
            resp.raise_for_status()
            return [b["name"] for b in resp.json()]

    def get_tree(self, full_name: str, branch: str = "main") -> list[dict]:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(
                f"{self.BASE_URL}/repos/{full_name}/git/trees/{branch}",
                params={"recursive": "1"},
                headers=self._headers(),
            )
            resp.raise_for_status()
            data = resp.json()
            entries = []
            for item in data.get("tree", []):
                entries.append(
                    {
                        "path": item["path"],
                        "type": "dir" if item.get("type") == "tree" else "file",
                        "size": item.get("size"),
                    }
                )
            return entries

    def get_file_content(self, full_name: str, path: str, branch: str = "main") -> dict:
        import base64

        with httpx.Client(timeout=20.0) as client:
            resp = client.get(
                f"{self.BASE_URL}/repos/{full_name}/contents/{path}",
                params={"ref": branch},
                headers=self._headers(),
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("type") != "file":
                raise ValueError(f"Path is not a file: {path}")
            raw = data.get("content", "")
            encoding = data.get("encoding", "base64")
            if encoding == "base64":
                content = base64.b64decode(raw).decode("utf-8", errors="replace")
            else:
                content = str(raw)
            return {"path": data.get("path", path), "content": content, "size": data.get("size", len(content))}

    def create_pull_request(
        self,
        full_name: str,
        title: str,
        body: str,
        head_branch: str,
        base_branch: str,
    ) -> dict:
        if not self.token:
            raise ValueError("GitHub token is required to create a pull request.")
        payload = {
            "title": title,
            "body": body,
            "head": head_branch,
            "base": base_branch,
            "draft": False,
        }
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                f"{self.BASE_URL}/repos/{full_name}/pulls",
                headers=self._headers(),
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()
