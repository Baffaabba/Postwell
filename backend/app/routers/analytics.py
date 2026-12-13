from fastapi import APIRouter, Depends, Query

from ..deps import WorkspaceContext, get_ws
from ..services import analytics

router = APIRouter(prefix="/api/analytics", tags=["analytics"])
Days = Query(30, ge=1, le=365)


@router.get("/overview")
def overview(days: int = Days, ctx: WorkspaceContext = Depends(get_ws)):
    return analytics.overview(ctx.db, ctx.workspace, days)


@router.get("/timeseries")
def timeseries(days: int = Days, ctx: WorkspaceContext = Depends(get_ws)):
    return analytics.timeseries(ctx.db, ctx.workspace, days)


@router.get("/best-times")
def best_times(days: int = Query(90, ge=7, le=365), ctx: WorkspaceContext = Depends(get_ws)):
    return analytics.best_times(ctx.db, ctx.workspace, days)


@router.get("/top-posts")
def top_posts(days: int = Days, limit: int = Query(10, le=50), ctx: WorkspaceContext = Depends(get_ws)):
    return analytics.top_posts(ctx.db, ctx.workspace, days, limit)


@router.get("/channels")
def channels(days: int = Days, ctx: WorkspaceContext = Depends(get_ws)):
    return analytics.by_channel(ctx.db, ctx.workspace, days)


@router.get("/sales-sources")
def sales_sources(days: int = Days, ctx: WorkspaceContext = Depends(get_ws)):
    return analytics.sales_by_source(ctx.db, ctx.workspace, days)
