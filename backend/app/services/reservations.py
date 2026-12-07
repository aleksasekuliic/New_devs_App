from decimal import Decimal
from typing import Dict, Any

from sqlalchemy import text

from app.core.database_pool import db_pool


async def _session():
    await db_pool.initialize()
    if not db_pool.session_factory:
        raise RuntimeError("Database pool not available")
    return db_pool.get_session()


async def calculate_monthly_revenue(property_id: str, tenant_id: str, month: int, year: int) -> Decimal:
    """
    Calculates revenue for a calendar month in the property's own timezone.
    A check-in at 2024-02-29 23:30 UTC is March 1st in Paris, so it counts for March.
    """
    query = text("""
        SELECT COALESCE(SUM(r.total_amount), 0) AS total
        FROM reservations r
        JOIN properties p ON p.id = r.property_id AND p.tenant_id = r.tenant_id
        WHERE r.property_id = :property_id
          AND r.tenant_id = :tenant_id
          AND (r.check_in_date AT TIME ZONE p.timezone) >= make_date(:year, :month, 1)
          AND (r.check_in_date AT TIME ZONE p.timezone) < make_date(:year, :month, 1) + INTERVAL '1 month'
    """)
    async with await _session() as session:
        result = await session.execute(
            query, {"property_id": property_id, "tenant_id": tenant_id, "month": month, "year": year}
        )
        return result.scalar_one()


async def calculate_total_revenue(property_id: str, tenant_id: str) -> Dict[str, Any]:
    """
    Aggregates revenue from database. Errors propagate: showing made-up revenue is worse than an error.
    """
    query = text("""
        SELECT COALESCE(SUM(total_amount), 0) AS total_revenue, COUNT(*) AS reservation_count
        FROM reservations
        WHERE property_id = :property_id AND tenant_id = :tenant_id
    """)
    async with await _session() as session:
        result = await session.execute(query, {"property_id": property_id, "tenant_id": tenant_id})
        row = result.one()

    return {
        "property_id": property_id,
        "tenant_id": tenant_id,
        "total": str(row.total_revenue),  # exact NUMERIC as string; rounded once at the API edge
        "currency": "USD",
        "count": row.reservation_count,
    }
