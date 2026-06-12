"""Multi-tenant support for DeepFlow.

Provides:
  - Tenant identity and lifecycle (active / suspended / archived / deleted)
  - Quota management (per-tenant resource limits)
  - Usage tracking (enforced at runtime)
  - TenantAware wrapper (transparent isolation around storage backends)

Usage::

    from deepflow.tenant import TenantManager, TenantQuota, TenantPlan

    mgr = TenantManager()
    tenant = mgr.register("acme-corp", plan=TenantPlan.PROFESSIONAL)
    mgr.check_quota("acme-corp", "workflows", increment=1)
    mgr.record_usage("acme-corp", workflows=1)
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TenantStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"
    DELETED = "deleted"


class TenantPlan(str, Enum):
    FREE = "free"
    BASIC = "basic"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"


@dataclass
class TenantQuota:
    """Resource limits for one tenant."""

    max_active_workflows: int = 10
    max_workflows_per_day: int = 100
    max_events_per_flow: int = 1000
    max_storage_mb: int = 100
    max_snapshots_per_flow: int = 10
    max_requests_per_minute: int = 60
    max_requests_per_day: int = 10000
    max_llm_requests_per_day: int = 1000
    max_tokens_per_day: int = 1_000_000
    # Feature flags
    allow_parallel: bool = False
    allow_subworkflows: bool = False
    allow_custom_skills: bool = False

    @classmethod
    def for_plan(cls, plan: TenantPlan) -> TenantQuota:
        mapping = {
            TenantPlan.FREE: cls(max_active_workflows=3, max_workflows_per_day=50, max_llm_requests_per_day=100, max_tokens_per_day=50_000, allow_parallel=False),
            TenantPlan.BASIC: cls(max_active_workflows=10, max_workflows_per_day=500, max_llm_requests_per_day=2000, max_tokens_per_day=500_000, allow_parallel=True),
            TenantPlan.PROFESSIONAL: cls(max_active_workflows=50, max_workflows_per_day=5000, max_llm_requests_per_day=20000, max_tokens_per_day=5_000_000, allow_parallel=True, allow_subworkflows=True, allow_custom_skills=True),
            TenantPlan.ENTERPRISE: cls(max_active_workflows=500, max_workflows_per_day=50000, max_llm_requests_per_day=200_000, max_tokens_per_day=50_000_000, allow_parallel=True, allow_subworkflows=True, allow_custom_skills=True),
        }
        return mapping[plan]

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_active_workflows": self.max_active_workflows,
            "max_workflows_per_day": self.max_workflows_per_day,
            "max_events_per_flow": self.max_events_per_flow,
            "max_storage_mb": self.max_storage_mb,
            "max_requests_per_minute": self.max_requests_per_minute,
            "max_llm_requests_per_day": self.max_llm_requests_per_day,
            "max_tokens_per_day": self.max_tokens_per_day,
            "allow_parallel": self.allow_parallel,
            "allow_subworkflows": self.allow_subworkflows,
            "allow_custom_skills": self.allow_custom_skills,
        }


@dataclass
class TenantUsage:
    """Current resource consumption for one tenant."""

    tenant_id: str
    active_workflows: int = 0
    workflows_today: int = 0
    total_workflows: int = 0
    storage_used_mb: float = 0.0
    total_events: int = 0
    total_snapshots: int = 0
    api_requests_today: int = 0
    llm_requests_today: int = 0
    tokens_today: int = 0
    last_reset: float = field(default_factory=time.time)

    def increment(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            if hasattr(self, k):
                setattr(self, k, getattr(self, k) + v)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "active_workflows": self.active_workflows,
            "workflows_today": self.workflows_today,
            "total_workflows": self.total_workflows,
            "storage_used_mb": self.storage_used_mb,
            "tokens_today": self.tokens_today,
        }


@dataclass
class Tenant:
    """One tenant record."""

    tenant_id: str
    name: str
    status: TenantStatus = TenantStatus.ACTIVE
    plan: TenantPlan = TenantPlan.FREE
    quota: TenantQuota = field(default_factory=TenantQuota)
    usage: TenantUsage | None = None
    api_key_hash: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.usage is None:
            self.usage = TenantUsage(tenant_id=self.tenant_id)


class QuotaExceededError(Exception):
    """Raised when a tenant exceeds its quota."""

    def __init__(self, tenant_id: str, resource: str, limit: int, current: int) -> None:
        super().__init__(
            f"Tenant {tenant_id!r} exceeded {resource} quota: "
            f"{current}/{limit}"
        )
        self.tenant_id = tenant_id
        self.resource = resource
        self.limit = limit
        self.current = current


class TenantManager:
    """In-memory tenant registry with quota enforcement.

    Phase 2 will back this with PostgreSQL.  For now, it is in-memory
    and suitable for single-process deployments.

    Usage::

        mgr = TenantManager()
        t = mgr.register("acme-corp", plan=TenantPlan.PROFESSIONAL)
        mgr.check_quota("acme-corp", "workflows", increment=1)
        mgr.record_usage("acme-corp", workflows=1)
    """

    def __init__(self) -> None:
        self._tenants: dict[str, Tenant] = {}

    # ------------------------------------------------------------------
    # Tenant lifecycle
    # ------------------------------------------------------------------

    def register(
        self,
        tenant_id: str,
        *,
        name: str = "",
        plan: TenantPlan = TenantPlan.FREE,
        api_key: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> Tenant:
        if tenant_id in self._tenants:
            raise ValueError(f"Tenant {tenant_id!r} already exists")
        quota = TenantQuota.for_plan(plan)
        tenant = Tenant(
            tenant_id=tenant_id,
            name=name or tenant_id,
            plan=plan,
            quota=quota,
            api_key_hash=self._hash_key(api_key) if api_key else "",
            metadata=metadata or {},
        )
        self._tenants[tenant_id] = tenant
        return tenant

    def get(self, tenant_id: str) -> Tenant:
        if tenant_id not in self._tenants:
            raise KeyError(f"Tenant {tenant_id!r} not found")
        return self._tenants[tenant_id]

    def delete(self, tenant_id: str) -> None:
        t = self.get(tenant_id)
        t.status = TenantStatus.DELETED
        t.updated_at = time.time()

    def list_active(self) -> list[Tenant]:
        return [t for t in self._tenants.values() if t.status == TenantStatus.ACTIVE]

    # ------------------------------------------------------------------
    # Quota enforcement
    # ------------------------------------------------------------------

    def quota_for(self, tenant_id: str) -> TenantQuota:
        return self.get(tenant_id).quota

    def check_quota(self, tenant_id: str, resource: str, *, increment: int = 1) -> None:
        """Raise QuotaExceededError if increment would exceed the tenant's quota.

        Resources checked (with their quota field):
          - "workflows"       → max_active_workflows
          - "workflows_today" → max_workflows_per_day
          - "events"          → max_events_per_flow
          - "storage_mb"      → max_storage_mb
          - "llm_requests"    → max_llm_requests_per_day
          - "tokens"          → max_tokens_per_day
          - "requests_per_min" → max_requests_per_minute
        """
        t = self.get(tenant_id)
        if t.status != TenantStatus.ACTIVE:
            raise QuotaExceededError(tenant_id, resource, 0, 0)

        usage = t.usage
        assert usage is not None

        resource_map: dict[str, tuple[int, int]] = {
            "workflows": (t.quota.max_active_workflows, usage.active_workflows),
            "workflows_today": (t.quota.max_workflows_per_day, usage.workflows_today),
            "events": (t.quota.max_events_per_flow, usage.total_events),
            "storage_mb": (t.quota.max_storage_mb, int(usage.storage_used_mb)),
            "llm_requests": (t.quota.max_llm_requests_per_day, usage.llm_requests_today),
            "tokens": (t.quota.max_tokens_per_day, usage.tokens_today),
            "requests_per_min": (t.quota.max_requests_per_minute, usage.api_requests_today),
        }
        if resource not in resource_map:
            return  # unknown resource — no quota check
        limit, current = resource_map[resource]
        if current + increment > limit:
            raise QuotaExceededError(tenant_id, resource, limit, current + increment)

    def record_usage(self, tenant_id: str, **kwargs: Any) -> None:
        """Increment usage counters for a tenant.

        Accepted kwargs: active_workflows, workflows_today, total_workflows,
        storage_used_mb, total_events, total_snapshots,
        api_requests_today, llm_requests_today, tokens_today.
        """
        t = self.get(tenant_id)
        assert t.usage is not None
        t.usage.increment(**kwargs)
        t.updated_at = time.time()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _hash_key(key: str) -> str:
        import hashlib
        return hashlib.sha256(key.encode()).hexdigest()[:16]

    def __len__(self) -> int:
        return len(self._tenants)

    def __repr__(self) -> str:
        return f"TenantManager(tenants={len(self._tenants)})"
