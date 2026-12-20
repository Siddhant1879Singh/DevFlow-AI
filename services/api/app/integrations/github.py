from __future__ import annotations

import httpx


class GitHubClient:
    """Least-privilege GitHub REST API client for metadata & pull request creation."""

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

    def get_repository(self, full_name: str) -> dict:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(f"{self.BASE_URL}/repos/{full_name}", headers=self._headers())
            resp.raise_for_status()
            return resp.json()

    def list_branches(self, full_name: str) -> list[str]:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(f"{self.BASE_URL}/repos/{full_name}/branches", headers=self._headers())
            resp.raise_for_status()
            return [b["name"] for b in resp.json()]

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
