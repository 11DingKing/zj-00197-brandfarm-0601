from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, and_
from typing import List, Optional
from collections import defaultdict

from app.database import get_db
from app.models import Farm, RatingResult, RatingThreshold
from app.schemas import (
    FarmWithRating, GradeStats, RankingResponse, RatingResultResponse,
)
from app.rating_service import (
    calculate_current_daily_egg, calculate_daily_cost,
    calculate_daily_revenue, calculate_feed_consumption, rate_farm,
)

router = APIRouter(prefix="/api/ranking", tags=["评级榜单"])


def _get_active_threshold(db: Session) -> Optional[RatingThreshold]:
    return db.query(RatingThreshold).filter(RatingThreshold.is_active == 1).first()


def _get_latest_ratings(db: Session) -> dict:
    subquery = (
        db.query(
            RatingResult.farm_id,
            func.max(RatingResult.rating_date).label("max_date")
        )
        .group_by(RatingResult.farm_id)
        .subquery()
    )

    latest_ratings = (
        db.query(RatingResult)
        .join(
            subquery,
            and_(
                RatingResult.farm_id == subquery.c.farm_id,
                RatingResult.rating_date == subquery.c.max_date
            )
        )
        .all()
    )

    return {r.farm_id: r for r in latest_ratings}


def _weighted_avg_margin(ratings: List[RatingResult]) -> float:
    total_revenue = sum(r.daily_revenue for r in ratings)
    if total_revenue == 0:
        return 0.0
    total_profit = sum(r.daily_profit for r in ratings)
    return round((total_profit / total_revenue) * 100, 2)


def _build_farm_with_rating(farm: Farm, rating: Optional[RatingResult] = None) -> FarmWithRating:
    current_egg = calculate_current_daily_egg(farm)
    feed = calculate_feed_consumption(farm, current_egg)
    daily_cost = calculate_daily_cost(farm, feed)
    daily_revenue = calculate_daily_revenue(farm, current_egg)

    return FarmWithRating(
        farm=farm,
        current_daily_egg=round(current_egg, 2),
        daily_cost=round(daily_cost, 2),
        daily_revenue=round(daily_revenue, 2),
        rating=rating,
    )


@router.post("/rerate-all", response_model=List[RatingResultResponse])
def rerate_all_farms(db: Session = Depends(get_db)):
    farms = db.query(Farm).all()
    threshold = _get_active_threshold(db)
    db.query(RatingResult).delete()
    db.commit()

    ratings = []
    for farm in farms:
        rating = rate_farm(farm, threshold)
        db.add(rating)
        ratings.append(rating)

    db.commit()
    for r in ratings:
        db.refresh(r)
    return ratings


@router.get("/benchmarks", response_model=List[FarmWithRating])
def get_benchmark_farms(
    limit: int = Query(20, ge=1, le=100),
    region: Optional[str] = Query(None, description="按区域筛选（省份或城市关键词）"),
    scale_min: Optional[int] = Query(None, ge=0, description="最小存栏规模"),
    scale_max: Optional[int] = Query(None, ge=0, description="最大存栏规模"),
    db: Session = Depends(get_db),
):
    query = (
        db.query(RatingResult)
        .join(Farm, RatingResult.farm_id == Farm.id)
        .filter(RatingResult.is_benchmark == 1)
    )

    if region:
        query = query.filter(Farm.location.like(f"%{region}%"))
    if scale_min is not None:
        query = query.filter(Farm.stock_scale >= scale_min)
    if scale_max is not None:
        query = query.filter(Farm.stock_scale <= scale_max)

    ratings = query.order_by(RatingResult.daily_profit.desc()).limit(limit).all()

    result = []
    for rating in ratings:
        farm = db.query(Farm).filter(Farm.id == rating.farm_id).first()
        if farm:
            result.append(_build_farm_with_rating(farm, rating))
    return result


@router.get("/grade-stats", response_model=List[GradeStats])
def get_grade_statistics(db: Session = Depends(get_db)):
    latest_ratings = _get_latest_ratings(db)

    grade_data = defaultdict(list)
    for rating in latest_ratings.values():
        grade_data[rating.overall_grade].append(rating)

    result = []
    grade_order = ["标杆", "优质", "良好", "一般", "待提升"]

    for grade in grade_order:
        if grade in grade_data and grade_data[grade]:
            ratings = grade_data[grade]
            count = len(ratings)
            avg_margin = _weighted_avg_margin(ratings)
            avg_daily_profit = round(sum(r.daily_profit for r in ratings) / count, 2)
            avg_intensification = round(
                sum(r.intensification_score for r in ratings) / count, 2
            )
            result.append(
                GradeStats(
                    grade=grade,
                    count=count,
                    avg_profit_margin=avg_margin,
                    avg_daily_profit=avg_daily_profit,
                    avg_intensification_score=avg_intensification,
                )
            )

    return result


@router.get("/full-ranking", response_model=RankingResponse)
def get_full_ranking(
    grade_filter: Optional[str] = Query(None, description="按综合等级过滤: 标杆/优质/良好/一般/待提升"),
    min_profit_level: Optional[str] = Query(None, description="最低盈利等级: S/A/B/C/D"),
    region: Optional[str] = Query(None, description="按区域筛选（省份或城市关键词）"),
    scale_min: Optional[int] = Query(None, ge=0, description="最小存栏规模"),
    scale_max: Optional[int] = Query(None, ge=0, description="最大存栏规模"),
    db: Session = Depends(get_db),
):
    query = db.query(Farm)
    if region:
        query = query.filter(Farm.location.like(f"%{region}%"))
    if scale_min is not None:
        query = query.filter(Farm.stock_scale >= scale_min)
    if scale_max is not None:
        query = query.filter(Farm.stock_scale <= scale_max)

    farms = query.all()
    latest_ratings = _get_latest_ratings(db)

    farm_ratings = []
    for farm in farms:
        rating = latest_ratings.get(farm.id)
        if rating:
            farm_ratings.append((farm, rating))

    if grade_filter:
        farm_ratings = [
            (f, r) for f, r in farm_ratings if r.overall_grade == grade_filter
        ]

    if min_profit_level:
        level_order = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}
        min_level = level_order.get(min_profit_level, 0)
        farm_ratings = [
            (f, r) for f, r in farm_ratings
            if level_order.get(r.profit_level, 0) >= min_level
        ]

    level_order = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}
    farm_ratings.sort(
        key=lambda x: (
            -level_order.get(x[1].profit_level, 0),
            -level_order.get(x[1].intensification_level, 0),
            -x[1].daily_profit,
        )
    )

    all_rankings = [_build_farm_with_rating(f, r) for f, r in farm_ratings]
    benchmarks = [
        fr for fr in all_rankings if fr.rating and fr.rating.is_benchmark == 1
    ]

    grade_data = defaultdict(list)
    for _, rating in farm_ratings:
        grade_data[rating.overall_grade].append(rating)

    grade_distribution = []
    grade_order = ["标杆", "优质", "良好", "一般", "待提升"]

    for grade in grade_order:
        if grade in grade_data and grade_data[grade]:
            ratings = grade_data[grade]
            count = len(ratings)
            avg_margin = _weighted_avg_margin(ratings)
            avg_daily_profit = round(sum(r.daily_profit for r in ratings) / count, 2)
            avg_intensification = round(
                sum(r.intensification_score for r in ratings) / count, 2
            )
            grade_distribution.append(
                GradeStats(
                    grade=grade,
                    count=count,
                    avg_profit_margin=avg_margin,
                    avg_daily_profit=avg_daily_profit,
                    avg_intensification_score=avg_intensification,
                )
            )

    return RankingResponse(
        total_farms=len(all_rankings),
        benchmarks=benchmarks,
        grade_distribution=grade_distribution,
        all_rankings=all_rankings,
    )


@router.get("/profit-level-stats")
def get_profit_level_statistics(db: Session = Depends(get_db)):
    latest_ratings = _get_latest_ratings(db)

    level_data = defaultdict(list)
    for rating in latest_ratings.values():
        level_data[rating.profit_level].append(rating)

    result = {}
    for level in ["S", "A", "B", "C", "D"]:
        if level in level_data and level_data[level]:
            ratings = level_data[level]
            count = len(ratings)
            result[level] = {
                "count": count,
                "avg_profit_margin": _weighted_avg_margin(ratings),
                "avg_daily_profit": round(sum(r.daily_profit for r in ratings) / count, 2),
            }

    return result


@router.get("/intensification-level-stats")
def get_intensification_level_statistics(db: Session = Depends(get_db)):
    latest_ratings = _get_latest_ratings(db)

    level_data = defaultdict(list)
    for rating in latest_ratings.values():
        level_data[rating.intensification_level].append(rating)

    result = {}
    for level in ["S", "A", "B", "C", "D"]:
        if level in level_data and level_data[level]:
            ratings = level_data[level]
            count = len(ratings)
            result[level] = {
                "count": count,
                "avg_intensification_score": round(
                    sum(r.intensification_score for r in ratings) / count, 2
                ),
                "avg_profit_margin": _weighted_avg_margin(ratings),
            }

    return result
