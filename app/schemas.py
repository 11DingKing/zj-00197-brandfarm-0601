from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from app.models import ProductionStatus


class FarmBase(BaseModel):
    name: str
    location: Optional[str] = None
    stock_scale: int = Field(..., ge=100, description="存栏规模（只）")
    daily_egg_base: float = Field(..., ge=0, description="满负荷日产蛋量（公斤）")
    automation_score: int = Field(..., ge=1, le=100, description="自动化集约化水平评分(1-100)")
    brand_score: int = Field(..., ge=1, le=100, description="品牌建设评分(1-100)")
    production_status: ProductionStatus
    ramp_up_progress: Optional[float] = Field(0.0, ge=0, le=1, description="爬坡进度(0-1)")
    feed_cost_per_kg: float = Field(..., ge=0, description="饲料成本（元/公斤）")
    labor_cost_per_day: float = Field(..., ge=0, description="每日人工成本（元）")
    other_cost_per_day: float = Field(..., ge=0, description="每日其他成本（元）")
    egg_sale_price_per_kg: float = Field(..., ge=0, description="鸡蛋售价（元/公斤）")


class FarmCreate(FarmBase):
    pass


class FarmUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    stock_scale: Optional[int] = None
    daily_egg_base: Optional[float] = None
    automation_score: Optional[int] = None
    brand_score: Optional[int] = None
    production_status: Optional[ProductionStatus] = None
    ramp_up_progress: Optional[float] = None
    feed_cost_per_kg: Optional[float] = None
    labor_cost_per_day: Optional[float] = None
    other_cost_per_day: Optional[float] = None
    egg_sale_price_per_kg: Optional[float] = None


class FarmResponse(FarmBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ProductionRecordBase(BaseModel):
    farm_id: int
    daily_egg_kg: float
    stock_count: Optional[int] = None
    feed_consumed_kg: Optional[float] = None
    notes: Optional[str] = None


class ProductionRecordCreate(ProductionRecordBase):
    pass


class ProductionRecordResponse(ProductionRecordBase):
    id: int
    record_date: datetime

    class Config:
        from_attributes = True


class RatingResultBase(BaseModel):
    farm_id: int
    profit_level: str
    intensification_level: str
    overall_grade: str
    profit_margin: float
    daily_profit: float
    monthly_profit: float
    annual_profit: float
    intensification_score: int
    is_benchmark: int = 0


class RatingResultResponse(RatingResultBase):
    id: int
    rating_date: datetime

    class Config:
        from_attributes = True


class FarmWithRating(BaseModel):
    farm: FarmResponse
    current_daily_egg: float
    daily_cost: float
    daily_revenue: float
    rating: Optional[RatingResultResponse] = None


class GradeStats(BaseModel):
    grade: str
    count: int
    avg_profit_margin: float
    avg_daily_profit: float
    avg_intensification_score: float


class RankingResponse(BaseModel):
    total_farms: int
    benchmarks: List[FarmWithRating]
    grade_distribution: List[GradeStats]
    all_rankings: List[FarmWithRating]
