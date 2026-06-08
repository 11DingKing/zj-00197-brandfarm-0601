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
    daily_revenue: float
    profit_margin: float
    daily_profit: float
    monthly_profit: float
    annual_profit: float
    intensification_score: int
    is_benchmark: int = 0


class RatingResultResponse(RatingResultBase):
    id: int
    rating_date: datetime
    threshold_config_id: Optional[int] = None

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


class RatingThresholdBase(BaseModel):
    name: str = Field(..., description="配置名称")
    description: Optional[str] = Field(None, description="配置说明")
    created_by: Optional[str] = Field(None, description="创建人")

    profit_s_min: float = Field(30.0, ge=0, description="S级盈利率阈值(%)")
    profit_a_min: float = Field(20.0, ge=0, description="A级盈利率阈值(%)")
    profit_b_min: float = Field(10.0, ge=0, description="B级盈利率阈值(%)")
    profit_c_min: float = Field(0.0, description="C级盈利率阈值(%)")

    intensification_s_min: int = Field(85, ge=0, le=100, description="S级集约化评分阈值")
    intensification_a_min: int = Field(70, ge=0, le=100, description="A级集约化评分阈值")
    intensification_b_min: int = Field(55, ge=0, le=100, description="B级集约化评分阈值")
    intensification_c_min: int = Field(40, ge=0, le=100, description="C级集约化评分阈值")

    benchmark_profit_levels: str = Field("S,A", description="标杆场盈利等级(逗号分隔)")
    benchmark_intensification_levels: str = Field("S,A", description="标杆场集约化等级(逗号分隔)")


class RatingThresholdCreate(RatingThresholdBase):
    pass


class RatingThresholdUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    profit_s_min: Optional[float] = None
    profit_a_min: Optional[float] = None
    profit_b_min: Optional[float] = None
    profit_c_min: Optional[float] = None
    intensification_s_min: Optional[int] = None
    intensification_a_min: Optional[int] = None
    intensification_b_min: Optional[int] = None
    intensification_c_min: Optional[int] = None
    benchmark_profit_levels: Optional[str] = None
    benchmark_intensification_levels: Optional[str] = None


class RatingThresholdResponse(RatingThresholdBase):
    id: int
    is_active: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class BenchmarkRecordBase(BaseModel):
    farm_id: int
    rating_result_id: Optional[int] = None
    threshold_config_id: Optional[int] = None
    reason: str
    certification_batch: Optional[str] = None
    rank_in_batch: Optional[int] = None


class BenchmarkRecordCreate(BenchmarkRecordBase):
    pass


class BenchmarkRecordResponse(BaseModel):
    id: int
    farm_id: int
    rating_result_id: Optional[int] = None
    threshold_config_id: Optional[int] = None
    certified_at: datetime
    reason: str
    certification_batch: Optional[str] = None
    rank_in_batch: Optional[int] = None
    farm_name: Optional[str] = None
    farm_location: Optional[str] = None
    profit_level: Optional[str] = None
    intensification_level: Optional[str] = None
    profit_margin: Optional[float] = None
    intensification_score: Optional[int] = None

    class Config:
        from_attributes = True


class BenchmarkCertificationResponse(BaseModel):
    batch_id: str
    certified_at: datetime
    threshold_config_id: int
    threshold_config_name: str
    total_certified: int
    records: List[BenchmarkRecordResponse]


class BenchmarkListQuery(BaseModel):
    region: Optional[str] = Field(None, description="按区域筛选（省份或城市关键词）")
    scale_min: Optional[int] = Field(None, ge=0, description="最小存栏规模")
    scale_max: Optional[int] = Field(None, ge=0, description="最大存栏规模")
    batch_id: Optional[str] = Field(None, description="按认定批次筛选")


class RerateResponse(BaseModel):
    threshold_config_id: int
    threshold_config_name: str
    total_farms: int
    rerated_count: int
    benchmark_count: int
    results: List[RatingResultResponse]
