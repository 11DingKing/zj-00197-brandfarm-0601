from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime

from app.database import get_db
from app.models import Farm, ProductionRecord, RatingResult, ProductionStatus, RatingThreshold
from app.schemas import (
    FarmCreate, FarmUpdate, FarmResponse,
    ProductionRecordCreate, ProductionRecordResponse,
    RatingResultResponse, FarmWithRating, GradeStats, RankingResponse,
)
from app.rating_service import (
    rate_farm, calculate_current_daily_egg,
    calculate_daily_cost, calculate_daily_revenue,
    calculate_feed_consumption, advance_ramp_up_progress,
)

router = APIRouter(prefix="/api/farms", tags=["养殖场管理"])


def _get_active_threshold(db: Session) -> Optional[RatingThreshold]:
    return db.query(RatingThreshold).filter(RatingThreshold.is_active == 1).first()


@router.post("/", response_model=FarmResponse)
def create_farm(farm_data: FarmCreate, db: Session = Depends(get_db)):
    farm = Farm(**farm_data.model_dump())
    db.add(farm)
    db.commit()
    db.refresh(farm)

    threshold = _get_active_threshold(db)
    rating = rate_farm(farm, threshold)
    db.add(rating)
    db.commit()

    return farm


@router.get("/", response_model=List[FarmResponse])
def list_farms(
    skip: int = 0,
    limit: int = 100,
    production_status: Optional[ProductionStatus] = None,
    db: Session = Depends(get_db),
):
    query = db.query(Farm)
    if production_status:
        query = query.filter(Farm.production_status == production_status)
    return query.offset(skip).limit(limit).all()


@router.get("/{farm_id}", response_model=FarmResponse)
def get_farm(farm_id: int, db: Session = Depends(get_db)):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()
    if not farm:
        raise HTTPException(status_code=404, detail="养殖场不存在")
    return farm


@router.put("/{farm_id}", response_model=FarmResponse)
def update_farm(farm_id: int, farm_data: FarmUpdate, db: Session = Depends(get_db)):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()
    if not farm:
        raise HTTPException(status_code=404, detail="养殖场不存在")

    update_data = farm_data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(farm, key, value)

    threshold = _get_active_threshold(db)
    db.query(RatingResult).filter(RatingResult.farm_id == farm_id).delete()
    rating = rate_farm(farm, threshold)
    db.add(rating)

    db.commit()
    db.refresh(farm)
    return farm


@router.post("/{farm_id}/advance-ramp-up", response_model=FarmResponse)
def advance_farm_ramp_up(
    farm_id: int,
    increment: float = Query(0.05, ge=0.01, le=0.5, description="爬坡进度增量"),
    db: Session = Depends(get_db),
):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()
    if not farm:
        raise HTTPException(status_code=404, detail="养殖场不存在")

    farm = advance_ramp_up_progress(farm, increment)

    threshold = _get_active_threshold(db)
    db.query(RatingResult).filter(RatingResult.farm_id == farm_id).delete()
    rating = rate_farm(farm, threshold)
    db.add(rating)

    db.commit()
    db.refresh(farm)
    return farm


@router.post("/{farm_id}/records", response_model=ProductionRecordResponse)
def add_production_record(
    farm_id: int,
    record_data: ProductionRecordCreate,
    db: Session = Depends(get_db),
):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()
    if not farm:
        raise HTTPException(status_code=404, detail="养殖场不存在")

    record = ProductionRecord(**record_data.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/{farm_id}/records", response_model=List[ProductionRecordResponse])
def get_production_records(
    farm_id: int,
    skip: int = 0,
    limit: int = 30,
    db: Session = Depends(get_db),
):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()
    if not farm:
        raise HTTPException(status_code=404, detail="养殖场不存在")

    records = (
        db.query(ProductionRecord)
        .filter(ProductionRecord.farm_id == farm_id)
        .order_by(ProductionRecord.record_date.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return records


@router.get("/{farm_id}/rating", response_model=RatingResultResponse)
def get_farm_rating(farm_id: int, db: Session = Depends(get_db)):
    rating = (
        db.query(RatingResult)
        .filter(RatingResult.farm_id == farm_id)
        .order_by(RatingResult.rating_date.desc())
        .first()
    )
    if not rating:
        raise HTTPException(status_code=404, detail="评级结果不存在")
    return rating


@router.get("/{farm_id}/detail", response_model=FarmWithRating)
def get_farm_detail(farm_id: int, db: Session = Depends(get_db)):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()
    if not farm:
        raise HTTPException(status_code=404, detail="养殖场不存在")

    current_egg = calculate_current_daily_egg(farm)
    feed = calculate_feed_consumption(farm, current_egg)
    daily_cost = calculate_daily_cost(farm, feed)
    daily_revenue = calculate_daily_revenue(farm, current_egg)

    rating = (
        db.query(RatingResult)
        .filter(RatingResult.farm_id == farm_id)
        .order_by(RatingResult.rating_date.desc())
        .first()
    )

    return FarmWithRating(
        farm=farm,
        current_daily_egg=round(current_egg, 2),
        daily_cost=round(daily_cost, 2),
        daily_revenue=round(daily_revenue, 2),
        rating=rating,
    )


@router.post("/{farm_id}/rerate", response_model=RatingResultResponse)
def rerate_farm(farm_id: int, db: Session = Depends(get_db)):
    farm = db.query(Farm).filter(Farm.id == farm_id).first()
    if not farm:
        raise HTTPException(status_code=404, detail="养殖场不存在")

    threshold = _get_active_threshold(db)
    db.query(RatingResult).filter(RatingResult.farm_id == farm_id).delete()
    rating = rate_farm(farm, threshold)
    db.add(rating)
    db.commit()
    db.refresh(rating)
    return rating
