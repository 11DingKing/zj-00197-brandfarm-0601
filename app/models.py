from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum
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
    profit_margin = Column(Float, nullable=False)
    daily_profit = Column(Float, nullable=False)
    monthly_profit = Column(Float, nullable=False)
    annual_profit = Column(Float, nullable=False)
    intensification_score = Column(Integer, nullable=False)
    is_benchmark = Column(Integer, default=0)

    farm = relationship("Farm", back_populates="rating_results")
