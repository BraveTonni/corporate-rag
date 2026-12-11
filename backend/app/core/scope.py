"""Enterprise scopes shared by API, services and repositories."""

GROUP_ENTERPRISE_ID = "group"
"""Reserved enterprise id that aggregates every enterprise for read-only queries."""


def is_group_scope(enterprise_id: str) -> bool:
    """Return True when the requested scope spans every enterprise."""
    return enterprise_id == GROUP_ENTERPRISE_ID
