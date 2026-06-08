from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
import uuid

from app.database import get_db
from app.models import Farm, RatingResult, RatingThreshold, BenchmarkRecord
from app.schemas import (
    RatingThresholdCreate, RatingThresholdUpdate, RatingThresholdResponse,
    BenchmarkRecordResponse, BenchmarkCertificationResponse, RerateResponse,
)
from app.rating_service import (
    rate_farm, is_benchmark_farm, generate_benchmark_reason,
    calculate_current_daily_egg, calculate_daily_cost, calculate_daily_revenue,
    calculate_feed_consumption,
)

router = APIRouter(prefix="/api/thresholds", tags=["分档阈值配置"])


def _get_active_threshold(db: Session) -> Optional[RatingThreshold]:
    return db.query(RatingThreshold).filter(RatingThreshold.is_active == 1).first()


@router.post("/", response_model=RatingThresholdResponse)
def create_threshold(
    data: RatingThresholdCreate,
    db: Session = Depends(get_db),
):
    if data.profit_s_min <= data.profit_a_min or data.profit_a_min <= data.profit_b_min or data.profit_b_min <= data.profit_c_min:
        raise HTTPException(
            status_code=400,
            detail="盈利阈值必须满足 S > A > B > C"
        )
    if data.intensification_s_min <= data.intensification_a_min or data.intensification_a_min <= data.intensification_b_min or data.intensification_b_min <= data.intensification_c_min:
        raise HTTPException(
            status_code=400,
            detail="集约化阈值必须满足 S > A > B > C"
        )

    threshold = RatingThreshold(**data.model_dump())
    db.add(threshold)
    db.commit()
    db.refresh(threshold)
    return threshold


@router.get("/", response_model=List[RatingThresholdResponse])
def list_thresholds(
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
):
    return (
        db.query(RatingThreshold)
        .order_by(RatingThreshold.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/active", response_model=RatingThresholdResponse)
def get_active_threshold(db: Session = Depends(get_db)):
    threshold = _get_active_threshold(db)
    if not threshold:
        raise HTTPException(status_code=404, detail="当前没有激活的阈值配置")
    return threshold


@router.post("/rerate", response_model=RerateResponse)
def rerate_all_farms_with_threshold(
    threshold_id: Optional[int] = Query(None, description="使用指定阈值配置ID，不传则使用当前激活的配置"),
    db: Session = Depends(get_db),
):
    if threshold_id:
        threshold = db.query(RatingThreshold).filter(RatingThreshold.id == threshold_id).first()
        if not threshold:
            raise HTTPException(status_code=404, detail="指定的阈值配置不存在")
    else:
        threshold = _get_active_threshold(db)
        if not threshold:
            raise HTTPException(status_code=404, detail="没有可用的阈值配置，请先创建并激活一个配置")

    farms = db.query(Farm).all()
    db.query(RatingResult).delete()
    db.commit()

    ratings = []
    benchmark_count = 0
    for farm in farms:
        rating = rate_farm(farm, threshold)
        db.add(rating)
        ratings.append(rating)
        if rating.is_benchmark == 1:
            benchmark_count += 1

    db.commit()
    for r in ratings:
        db.refresh(r)

    return RerateResponse(
        threshold_config_id=threshold.id,
        threshold_config_name=threshold.name,
        total_farms=len(farms),
        rerated_count=len(ratings),
        benchmark_count=benchmark_count,
        results=ratings,
    )


@router.post("/certify-benchmarks", response_model=BenchmarkCertificationResponse)
def certify_benchmark_farms(
    threshold_id: Optional[int] = Query(None, description="使用指定阈值配置ID，不传则使用当前激活的配置"),
    db: Session = Depends(get_db),
):
    if threshold_id:
        threshold = db.query(RatingThreshold).filter(RatingThreshold.id == threshold_id).first()
        if not threshold:
            raise HTTPException(status_code=404, detail="指定的阈值配置不存在")
    else:
        threshold = _get_active_threshold(db)
        if not threshold:
            raise HTTPException(status_code=404, detail="没有可用的阈值配置，请先创建并激活一个配置")

    batch_id = f"BENCH-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"

    farms = db.query(Farm).all()

    benchmark_farms = []
    for farm in farms:
        rating = rate_farm(farm, threshold)
        if rating.is_benchmark == 1:
            benchmark_farms.append((farm, rating))

    level_order = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}
    benchmark_farms.sort(
        key=lambda x: (
            -level_order.get(x[1].profit_level, 0),
            -level_order.get(x[1].intensification_level, 0),
            -x[1].daily_profit,
        )
    )

    records = []
    rank = 1
    for farm, rating in benchmark_farms:
        reason = generate_benchmark_reason(
            farm=farm,
            profit_margin=rating.profit_margin,
            profit_level=rating.profit_level,
            intensification_score=rating.intensification_score,
            intensification_level=rating.intensification_level,
            daily_profit=rating.daily_profit,
        )

        db_rating = (
            db.query(RatingResult)
            .filter(RatingResult.farm_id == farm.id)
            .order_by(RatingResult.rating_date.desc())
            .first()
        )

        record = BenchmarkRecord(
            farm_id=farm.id,
            rating_result_id=db_rating.id if db_rating else None,
            threshold_config_id=threshold.id,
            reason=reason,
            certification_batch=batch_id,
            rank_in_batch=rank,
        )
        db.add(record)
        records.append(record)
        rank += 1

    db.commit()

    response_records = []
    for i, record in enumerate(records):
        db.refresh(record)
        farm, rating = benchmark_farms[i]
        resp = BenchmarkRecordResponse(
            id=record.id,
            farm_id=record.farm_id,
            rating_result_id=record.rating_result_id,
            threshold_config_id=record.threshold_config_id,
            certified_at=record.certified_at,
            reason=record.reason,
            certification_batch=record.certification_batch,
            rank_in_batch=record.rank_in_batch,
            farm_name=farm.name,
            farm_location=farm.location,
            profit_level=rating.profit_level,
            intensification_level=rating.intensification_level,
            profit_margin=rating.profit_margin,
            intensification_score=rating.intensification_score,
        )
        response_records.append(resp)

    return BenchmarkCertificationResponse(
        batch_id=batch_id,
        certified_at=datetime.now(),
        threshold_config_id=threshold.id,
        threshold_config_name=threshold.name,
        total_certified=len(response_records),
        records=response_records,
    )


@router.get("/benchmark-records", response_model=List[BenchmarkRecordResponse])
def list_benchmark_records(
    region: Optional[str] = Query(None, description="按区域筛选（省份或城市关键词）"),
    scale_min: Optional[int] = Query(None, ge=0, description="最小存栏规模"),
    scale_max: Optional[int] = Query(None, ge=0, description="最大存栏规模"),
    batch_id: Optional[str] = Query(None, description="按认定批次筛选"),
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    query = (
        db.query(BenchmarkRecord)
        .join(Farm, BenchmarkRecord.farm_id == Farm.id)
    )

    if batch_id:
        query = query.filter(BenchmarkRecord.certification_batch == batch_id)

    if region:
        query = query.filter(Farm.location.like(f"%{region}%"))

    if scale_min is not None:
        query = query.filter(Farm.stock_scale >= scale_min)

    if scale_max is not None:
        query = query.filter(Farm.stock_scale <= scale_max)

    query = query.order_by(BenchmarkRecord.certification_batch.desc(), BenchmarkRecord.rank_in_batch.asc())

    records = query.offset(skip).limit(limit).all()

    result = []
    for record in records:
        farm = db.query(Farm).filter(Farm.id == record.farm_id).first()
        rating = None
        if record.rating_result_id:
            rating = db.query(RatingResult).filter(RatingResult.id == record.rating_result_id).first()

        resp = BenchmarkRecordResponse(
            id=record.id,
            farm_id=record.farm_id,
            rating_result_id=record.rating_result_id,
            threshold_config_id=record.threshold_config_id,
            certified_at=record.certified_at,
            reason=record.reason,
            certification_batch=record.certification_batch,
            rank_in_batch=record.rank_in_batch,
            farm_name=farm.name if farm else None,
            farm_location=farm.location if farm else None,
            profit_level=rating.profit_level if rating else None,
            intensification_level=rating.intensification_level if rating else None,
            profit_margin=rating.profit_margin if rating else None,
            intensification_score=rating.intensification_score if rating else None,
        )
        result.append(resp)

    return result


@router.get("/benchmark-batches")
def list_benchmark_batches(db: Session = Depends(get_db)):
    records = (
        db.query(BenchmarkRecord)
        .order_by(BenchmarkRecord.certified_at.desc())
        .all()
    )

    batches = {}
    for record in records:
        batch_id = record.certification_batch
        if batch_id not in batches:
            batches[batch_id] = {
                "batch_id": batch_id,
                "certified_at": record.certified_at,
                "threshold_config_id": record.threshold_config_id,
                "count": 0,
            }
        batches[batch_id]["count"] += 1

    result = []
    for batch_id, info in sorted(batches.items(), key=lambda x: x[1]["certified_at"], reverse=True):
        threshold = None
        if info["threshold_config_id"]:
            threshold = db.query(RatingThreshold).filter(RatingThreshold.id == info["threshold_config_id"]).first()
        result.append({
            **info,
            "threshold_config_name": threshold.name if threshold else None,
        })

    return result


@router.get("/{threshold_id}", response_model=RatingThresholdResponse)
def get_threshold(threshold_id: int, db: Session = Depends(get_db)):
    threshold = db.query(RatingThreshold).filter(RatingThreshold.id == threshold_id).first()
    if not threshold:
        raise HTTPException(status_code=404, detail="阈值配置不存在")
    return threshold


@router.put("/{threshold_id}", response_model=RatingThresholdResponse)
def update_threshold(
    threshold_id: int,
    data: RatingThresholdUpdate,
    db: Session = Depends(get_db),
):
    threshold = db.query(RatingThreshold).filter(RatingThreshold.id == threshold_id).first()
    if not threshold:
        raise HTTPException(status_code=404, detail="阈值配置不存在")

    update_data = data.model_dump(exclude_unset=True)

    if "profit_s_min" in update_data or "profit_a_min" in update_data or "profit_b_min" in update_data or "profit_c_min" in update_data:
        s = update_data.get("profit_s_min", threshold.profit_s_min)
        a = update_data.get("profit_a_min", threshold.profit_a_min)
        b = update_data.get("profit_b_min", threshold.profit_b_min)
        c = update_data.get("profit_c_min", threshold.profit_c_min)
        if s <= a or a <= b or b <= c:
            raise HTTPException(status_code=400, detail="盈利阈值必须满足 S > A > B > C")

    if "intensification_s_min" in update_data or "intensification_a_min" in update_data or "intensification_b_min" in update_data or "intensification_c_min" in update_data:
        s = update_data.get("intensification_s_min", threshold.intensification_s_min)
        a = update_data.get("intensification_a_min", threshold.intensification_a_min)
        b = update_data.get("intensification_b_min", threshold.intensification_b_min)
        c = update_data.get("intensification_c_min", threshold.intensification_c_min)
        if s <= a or a <= b or b <= c:
            raise HTTPException(status_code=400, detail="集约化阈值必须满足 S > A > B > C")

    for key, value in update_data.items():
        setattr(threshold, key, value)

    db.commit()
    db.refresh(threshold)
    return threshold


@router.post("/{threshold_id}/activate", response_model=RatingThresholdResponse)
def activate_threshold(threshold_id: int, db: Session = Depends(get_db)):
    threshold = db.query(RatingThreshold).filter(RatingThreshold.id == threshold_id).first()
    if not threshold:
        raise HTTPException(status_code=404, detail="阈值配置不存在")

    db.query(RatingThreshold).filter(RatingThreshold.is_active == 1).update({"is_active": 0})
    threshold.is_active = 1
    db.commit()
    db.refresh(threshold)
    return threshold


@router.delete("/{threshold_id}")
def delete_threshold(threshold_id: int, db: Session = Depends(get_db)):
    threshold = db.query(RatingThreshold).filter(RatingThreshold.id == threshold_id).first()
    if not threshold:
        raise HTTPException(status_code=404, detail="阈值配置不存在")

    if threshold.is_active == 1:
        raise HTTPException(status_code=400, detail="无法删除当前激活的配置，请先激活其他配置")

    db.delete(threshold)
    db.commit()
    return {"message": "删除成功"}
