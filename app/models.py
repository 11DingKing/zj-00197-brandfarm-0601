from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base
import enum


class ProductionStatus(str, enum.Enum):
    FULL_LOAD = "full_load"
    RAMP_UP = "ramp_up"
    PRODUCTION_CUT = "production_cut"


class Farm(Base):
    __tablename__ = "farms"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    location = Column(String(200))
    stock_scale = Column(Integer, nullable=False)
    daily_egg_base = Column(Float, nullable=False)
    automation_score = Column(Integer, nullable=False)
    brand_score = Column(Integer, nullable=False)
    production_status = Column(Enum(ProductionStatus), nullable=False)
    ramp_up_progress = Column(Float, default=0.0)
    feed_cost_per_kg = Column(Float, nullable=False)
    labor_cost_per_day = Column(Float, nullable=False)
    other_cost_per_day = Column(Float, nullable=False)
    egg_sale_price_per_kg = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    production_records = relationship("ProductionRecord", back_populates="farm")
    rating_results = relationship("RatingResult", back_populates="farm")
    benchmark_records = relationship("BenchmarkRecord", back_populates="farm")


class ProductionRecord(Base):
    __tablename__ = "production_records"

    id = Column(Integer, primary_key=True, index=True)
    farm_id = Column(Integer, ForeignKey("farms.id"), nullable=False)
    record_date = Column(DateTime(timezone=True), server_default=func.now())
    daily_egg_kg = Column(Float, nullable=False)
    stock_count = Column(Integer)
    feed_consumed_kg = Column(Float)
    notes = Column(String(500))

    farm = relationship("Farm", back_populates="production_records")


class RatingResult(Base):
    __tablename__ = "rating_results"

    id = Column(Integer, primary_key=True, index=True)
    farm_id = Column(Integer, ForeignKey("farms.id"), nullable=False)
    rating_date = Column(DateTime(timezone=True), server_default=func.now())
    profit_level = Column(String(20), nullable=False)
    intensification_level = Column(String(20), nullable=False)
    overall_grade = Column(String(20), nullable=False)
    daily_revenue = Column(Float, nullable=False)
    profit_margin = Column(Float, nullable=False)
    daily_profit = Column(Float, nullable=False)
    monthly_profit = Column(Float, nullable=False)
    annual_profit = Column(Float, nullable=False)
    intensification_score = Column(Integer, nullable=False)
    is_benchmark = Column(Integer, default=0)
    threshold_config_id = Column(Integer, ForeignKey("rating_thresholds.id"), nullable=True)

    farm = relationship("Farm", back_populates="rating_results")
    threshold_config = relationship("RatingThreshold")


class RatingThreshold(Base):
    __tablename__ = "rating_thresholds"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    description = Column(String(500), nullable=True)
    is_active = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    created_by = Column(String(100), nullable=True)

    profit_s_min = Column(Float, default=30.0)
    profit_a_min = Column(Float, default=20.0)
    profit_b_min = Column(Float, default=10.0)
    profit_c_min = Column(Float, default=0.0)

    intensification_s_min = Column(Integer, default=85)
    intensification_a_min = Column(Integer, default=70)
    intensification_b_min = Column(Integer, default=55)
    intensification_c_min = Column(Integer, default=40)

    benchmark_profit_levels = Column(String(50), default="S,A")
    benchmark_intensification_levels = Column(String(50), default="S,A")


class BenchmarkRecord(Base):
    __tablename__ = "benchmark_records"

    id = Column(Integer, primary_key=True, index=True)
    farm_id = Column(Integer, ForeignKey("farms.id"), nullable=False)
    rating_result_id = Column(Integer, ForeignKey("rating_results.id"), nullable=True)
    threshold_config_id = Column(Integer, ForeignKey("rating_thresholds.id"), nullable=True)
    certified_at = Column(DateTime(timezone=True), server_default=func.now())
    reason = Column(Text, nullable=False)
    certification_batch = Column(String(100), nullable=True)
    rank_in_batch = Column(Integer, nullable=True)

    farm = relationship("Farm", back_populates="benchmark_records")
    rating_result = relationship("RatingResult")
    threshold_config = relationship("RatingThreshold")
