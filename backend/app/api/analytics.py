"""Analytics endpoints returning Recharts-ready aggregated data."""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.container import AppContainer, get_container
from app.models.schemas import (
    AnalyticsSummaryResponse,
    CategoryAnalyticsResponse,
    DailyAnalyticsResponse,
    MonthlyAnalyticsResponse,
    WeekdayAnalyticsResponse,
)

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/summary", response_model=AnalyticsSummaryResponse)
def analytics_summary(container: AppContainer = Depends(get_container)) -> AnalyticsSummaryResponse:
    """Summary KPIs computed from validated Excel records."""
    return container.analytics_service.get_summary()


@router.get("/monthly", response_model=MonthlyAnalyticsResponse)
def analytics_monthly(container: AppContainer = Depends(get_container)) -> MonthlyAnalyticsResponse:
    """Monthly totals, averages, counts, and month-over-month comparisons."""
    return container.analytics_service.get_monthly()


@router.get("/daily", response_model=DailyAnalyticsResponse)
def analytics_daily(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    month: Optional[str] = Query(default=None),
    container: AppContainer = Depends(get_container),
) -> DailyAnalyticsResponse:
    """Daily profit time-series data."""
    return container.analytics_service.get_daily(
        start_date=start_date,
        end_date=end_date,
        month=month,
    )


@router.get("/weekday", response_model=WeekdayAnalyticsResponse)
def analytics_weekday(container: AppContainer = Depends(get_container)) -> WeekdayAnalyticsResponse:
    """Weekday breakdown ordered logically Monday through Sunday."""
    return container.analytics_service.get_weekday()


@router.get("/category", response_model=CategoryAnalyticsResponse)
def analytics_category(container: AppContainer = Depends(get_container)) -> CategoryAnalyticsResponse:
    """Category-wise totals, averages, and shares."""
    return container.analytics_service.get_category()
