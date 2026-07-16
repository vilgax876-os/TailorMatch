"""ATS Connector Service — Base classes and adapters for ATS integrations.

Supports Greenhouse, Lever, Workday, and a generic webhook connector.
"""

import json
import os
from abc import ABC, abstractmethod
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.models.user import User


class ATSConfig:
    """Configuration for an ATS connection."""

    def __init__(
        self,
        api_key: str = "",
        api_secret: str = "",
        subdomain: str = "",
        base_url: str = "",
        webhook_url: str = "",
        webhook_secret: str = "",
    ):
        self.api_key = api_key
        self.api_secret = api_secret
        self.subdomain = subdomain
        self.base_url = base_url
        self.webhook_url = webhook_url
        self.webhook_secret = webhook_secret


class BaseATSConnector(ABC):
    """Abstract base class for ATS connectors."""

    def __init__(self, config: ATSConfig):
        self.config = config
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers=self._build_headers(),
        )

    @abstractmethod
    def _build_headers(self) -> dict[str, str]:
        """Build HTTP headers for the ATS API."""
        pass

    @abstractmethod
    async def sync_jobs(self) -> list[dict]:
        """Fetch jobs from the ATS and return them as standardized dicts."""
        pass

    @abstractmethod
    async def push_candidate(self, candidate: dict, job_id: str) -> dict:
        """Push a candidate application to the ATS for a specific job."""
        pass

    @abstractmethod
    async def get_job(self, job_id: str) -> Optional[dict]:
        """Get a specific job from the ATS."""
        pass

    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()


class GreenhouseConnector(BaseATSConnector):
    """Greenhouse ATS connector using Harvest API."""

    def _build_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Basic {self.config.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def sync_jobs(self) -> list[dict]:
        """Fetch jobs from Greenhouse."""
        url = f"https://harvest.greenhouse.io/v1/jobs"
        params = {"per_page": 100, "status": "open"}
        response = await self.client.get(url, params=params)
        response.raise_for_status()
        jobs_data = response.json()

        standardized = []
        for job in jobs_data:
            standardized.append({
                "external_id": str(job["id"]),
                "title": job.get("title", ""),
                "description": self._extract_description(job),
                "location": job.get("location", {}).get("name", ""),
                "department": job.get("departments", [{}])[0].get("name", "") if job.get("departments") else "",
                "employment_type": job.get("employment_type", ""),
                "url": job.get("absolute_url", ""),
                "created_at": job.get("created_at", ""),
                "source": "greenhouse",
            })

        return standardized

    async def push_candidate(self, candidate: dict, job_id: str) -> dict:
        """Submit a candidate application to Greenhouse."""
        url = f"https://harvest.greenhouse.io/v1/applications"
        payload = {
            "job_id": int(job_id),
            "candidate": {
                "first_name": candidate.get("first_name", ""),
                "last_name": candidate.get("last_name", ""),
                "email": candidate.get("email", ""),
                "phone": candidate.get("phone", ""),
                "resume": candidate.get("resume_text", ""),
            },
            "notes": candidate.get("notes", ""),
        }
        response = await self.client.post(url, json=payload)
        response.raise_for_status()
        return response.json()

    async def get_job(self, job_id: str) -> Optional[dict]:
        url = f"https://harvest.greenhouse.io/v1/jobs/{job_id}"
        try:
            response = await self.client.get(url)
            response.raise_for_status()
            job = response.json()
            return {
                "external_id": str(job["id"]),
                "title": job.get("title", ""),
                "description": self._extract_description(job),
                "location": job.get("location", {}).get("name", ""),
                "source": "greenhouse",
            }
        except httpx.HTTPError:
            return None

    def _extract_description(self, job: dict) -> str:
        """Extract description from Greenhouse job structure."""
        content_parts = []
        for office in job.get("offices", []):
            if office.get("description"):
                content_parts.append(office["description"])
        return "\n".join(content_parts) or job.get("content", "")


class LeverConnector(BaseATSConnector):
    """Lever ATS connector using Lever API."""

    def _build_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

    async def sync_jobs(self) -> list[dict]:
        """Fetch jobs from Lever."""
        url = f"https://api.lever.co/v1/postings"
        params = {"limit": 100}
        if self.config.subdomain:
            url = f"https://api.lever.co/v1/postings?includePending=true"

        try:
            response = await self.client.get(
                f"https://api.lever.co/v1/postings?limit=100",
                auth=(self.config.api_key, self.config.api_secret or ""),
            )
            response.raise_for_status()
            jobs_data = response.json().get("data", [])
        except httpx.HTTPError:
            # Fall back to public postings API
            url = f"https://api.lever.co/v1/postings/{self.config.subdomain}?limit=100" if self.config.subdomain else f"https://api.lever.co/v1/postings?limit=100"
            response = await self.client.get(url)
            response.raise_for_status()
            jobs_data = response.json().get("data", [])

        standardized = []
        for job in jobs_data:
            standardized.append({
                "external_id": job.get("id", ""),
                "title": job.get("text", ""),
                "description": self._extract_description(job),
                "location": job.get("categories", {}).get("location", ""),
                "department": job.get("categories", {}).get("team", ""),
                "employment_type": job.get("categories", {}).get("commitment", ""),
                "url": job.get("hostedUrl", ""),
                "created_at": job.get("createdAt", ""),
                "source": "lever",
            })

        return standardized

    async def push_candidate(self, candidate: dict, job_id: str) -> dict:
        """Submit a candidate application to Lever."""
        url = f"https://api.lever.co/v1/applications"
        payload = {
            "postingId": job_id,
            "name": f"{candidate.get('first_name', '')} {candidate.get('last_name', '')}".strip(),
            "email": candidate.get("email", ""),
            "phone": candidate.get("phone", ""),
            "resume": candidate.get("resume_text", ""),
            "notes": candidate.get("notes", ""),
        }
        response = await self.client.post(
            url,
            json=payload,
            auth=(self.config.api_key, self.config.api_secret or ""),
        )
        response.raise_for_status()
        return response.json()

    async def get_job(self, job_id: str) -> Optional[dict]:
        url = f"https://api.lever.co/v1/postings/{job_id}"
        try:
            response = await self.client.get(url)
            response.raise_for_status()
            job = response.json().get("data", {})
            return {
                "external_id": job.get("id", ""),
                "title": job.get("text", ""),
                "description": self._extract_description(job),
                "location": job.get("categories", {}).get("location", ""),
                "source": "lever",
            }
        except httpx.HTTPError:
            return None

    def _extract_description(self, job: dict) -> str:
        """Extract description from Lever job structure."""
        desc = job.get("descriptionPlain", "") or job.get("description", "") or ""
        return desc


class WorkdayConnector(BaseATSConnector):
    """Workday ATS connector using Workday Recruiting API."""

    def _build_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

    async def sync_jobs(self) -> list[dict]:
        """Fetch jobs from Workday."""
        # Workday API requires tenant-specific URL
        base = self.config.base_url or f"https://wd2.services.myworkday.com"
        url = f"{base}/ccx/api/v1/jobs"
        headers = {
            **self._build_headers(),
            "Accept": "application/json",
        }
        response = await self.client.get(url, headers=headers)
        response.raise_for_status()
        jobs_data = response.json()

        standardized = []
        for job in jobs_data:
            standardized.append({
                "external_id": job.get("id", ""),
                "title": job.get("title", ""),
                "description": job.get("description", ""),
                "location": job.get("location", {}).get("name", ""),
                "department": job.get("department", ""),
                "employment_type": job.get("employmentType", ""),
                "url": job.get("url", ""),
                "created_at": job.get("postedDate", ""),
                "source": "workday",
            })

        return standardized

    async def push_candidate(self, candidate: dict, job_id: str) -> dict:
        """Submit a candidate to Workday."""
        base = self.config.base_url or f"https://wd2.services.myworkday.com"
        url = f"{base}/ccx/api/v1/jobs/{job_id}/candidates"
        payload = {
            "firstName": candidate.get("first_name", ""),
            "lastName": candidate.get("last_name", ""),
            "email": candidate.get("email", ""),
            "phone": candidate.get("phone", ""),
            "resume": candidate.get("resume_text", ""),
        }
        response = await self.client.post(url, json=payload)
        response.raise_for_status()
        return response.json()

    async def get_job(self, job_id: str) -> Optional[dict]:
        base = self.config.base_url or f"https://wd2.services.myworkday.com"
        url = f"{base}/ccx/api/v1/jobs/{job_id}"
        try:
            response = await self.client.get(url)
            response.raise_for_status()
            job = response.json()
            return {
                "external_id": job.get("id", ""),
                "title": job.get("title", ""),
                "description": job.get("description", ""),
                "location": job.get("location", {}).get("name", ""),
                "source": "workday",
            }
        except httpx.HTTPError:
            return None


class WebhookATSConnector(BaseATSConnector):
    """Generic webhook-based ATS connector for custom integrations."""

    def _build_headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "X-API-Key": self.config.api_key,
        }

    async def sync_jobs(self) -> list[dict]:
        """Fetch jobs via webhook callback."""
        if not self.config.webhook_url:
            return []
        try:
            response = await self.client.post(
                self.config.webhook_url,
                json={"action": "sync_jobs", "payload": {}},
            )
            response.raise_for_status()
            data = response.json()
            return data.get("jobs", data if isinstance(data, list) else [])
        except httpx.HTTPError:
            return []

    async def push_candidate(self, candidate: dict, job_id: str) -> dict:
        """Push candidate via webhook."""
        if not self.config.webhook_url:
            return {"error": "No webhook URL configured"}
        response = await self.client.post(
            self.config.webhook_url,
            json={
                "action": "push_candidate",
                "payload": {
                    "job_id": job_id,
                    "candidate": candidate,
                },
            },
        )
        response.raise_for_status()
        return response.json()

    async def get_job(self, job_id: str) -> Optional[dict]:
        if not self.config.webhook_url:
            return None
        try:
            response = await self.client.post(
                self.config.webhook_url,
                json={"action": "get_job", "payload": {"job_id": job_id}},
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError:
            return None


def create_connector(ats_type: str, config: ATSConfig) -> BaseATSConnector:
    """Factory function to create the appropriate ATS connector."""
    connectors = {
        "greenhouse": GreenhouseConnector,
        "lever": LeverConnector,
        "workday": WorkdayConnector,
        "webhook": WebhookATSConnector,
    }
    connector_class = connectors.get(ats_type.lower())
    if not connector_class:
        raise ValueError(f"Unsupported ATS type: {ats_type}. Supported: {', '.join(connectors.keys())}")
    return connector_class(config)


# ATS credential storage helpers

def save_ats_credentials(
    db: Session,
    user_id: str,
    ats_type: str,
    credentials: dict,
    label: str = "",
):
    """Save ATS credentials for a user.

    Credentials are stored in the user's credits_remaining JSON field
    under an 'ats_connections' key. In production, use encrypted storage.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise ValueError("User not found")

    try:
        data = json.loads(user.credits_remaining) if user.credits_remaining else {}
    except (json.JSONDecodeError, TypeError):
        data = {}

    if "ats_connections" not in data:
        data["ats_connections"] = []

    # Find existing connection by type and label, or add new
    for conn in data["ats_connections"]:
        if conn.get("type") == ats_type and conn.get("label") == label:
            conn.update(credentials)
            break
    else:
        data["ats_connections"].append({
            "type": ats_type,
            "label": label or ats_type,
            **credentials,
        })

    user.credits_remaining = json.dumps(data)
    db.commit()


def get_ats_credentials(
    db: Session,
    user_id: str,
    ats_type: Optional[str] = None,
    label: Optional[str] = None,
) -> list[dict]:
    """Get ATS credentials for a user."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.credits_remaining:
        return []

    try:
        data = json.loads(user.credits_remaining)
    except (json.JSONDecodeError, TypeError):
        return []

    connections = data.get("ats_connections", [])
    if ats_type:
        connections = [c for c in connections if c.get("type") == ats_type]
    if label:
        connections = [c for c in connections if c.get("label") == label]

    return connections


def delete_ats_credentials(db: Session, user_id: str, ats_type: str, label: str = ""):
    """Delete ATS credentials for a user."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.credits_remaining:
        return

    try:
        data = json.loads(user.credits_remaining)
    except (json.JSONDecodeError, TypeError):
        return

    data["ats_connections"] = [
        c for c in data.get("ats_connections", [])
        if not (c.get("type") == ats_type and (not label or c.get("label") == label))
    ]

    user.credits_remaining = json.dumps(data)
    db.commit()