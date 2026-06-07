from app.models import Farm, ProductionStatus, RatingResult
from datetime import datetime


def calculate_current_daily_egg(farm: Farm) -> float:
    """
    根据生产状态计算当前实际日产蛋量
    - full_load: 满负荷生产，100%产能
    - ramp_up: 爬坡阶段，根据ramp_up_progress逐步恢复产能 (30% -> 100%)
    - production_cut: 减产阶段，产能约60%-85%
    """
    base = farm.daily_egg_base

    if farm.production_status == ProductionStatus.FULL_LOAD:
        return base
    elif farm.production_status == ProductionStatus.RAMP_UP:
        min_ratio = 0.3
        max_ratio = 1.0
        ratio = min_ratio + (max_ratio - min_ratio) * farm.ramp_up_progress
        return base * ratio
    elif farm.production_status == ProductionStatus.PRODUCTION_CUT:
        return base * 0.75
    return base


def calculate_feed_consumption(farm: Farm, daily_egg_kg: float) -> float:
    """
    计算每日饲料消耗量
    蛋料比约 2.2:1 (每产1kg鸡蛋消耗2.2kg饲料)
    集约化程度越高，蛋料比越低
    """
    efficiency = 1.0 + (farm.automation_score - 50) * 0.003
    feed_ratio = 2.2 / max(efficiency, 0.7)
    return daily_egg_kg * feed_ratio


def calculate_daily_cost(farm: Farm, feed_consumed_kg: float) -> float:
    """
    计算每日总成本
    集约化程度高的场子人工和管理成本更低
    """
    feed_cost = feed_consumed_kg * farm.feed_cost_per_kg

    cost_efficiency = 1.0 + (farm.automation_score - 50) * 0.004
    labor_cost = farm.labor_cost_per_day / max(cost_efficiency, 0.6)
    other_cost = farm.other_cost_per_day / max(cost_efficiency, 0.7)

    return feed_cost + labor_cost + other_cost


def calculate_daily_revenue(farm: Farm, daily_egg_kg: float) -> float:
    """
    计算每日收入
    品牌蛋可获得溢价:
    - 品牌评分>=80: 溢价20%-40%
    - 品牌评分60-79: 溢价5%-20%
    - 品牌评分40-59: 平价
    - 品牌评分<40: 折价0%-15%
    """
    base_revenue = daily_egg_kg * farm.egg_sale_price_per_kg
    if farm.brand_score >= 80:
        brand_premium = 1.2 + (farm.brand_score - 80) * 0.01
    elif farm.brand_score >= 60:
        brand_premium = 1.05 + (farm.brand_score - 60) * 0.0075
    elif farm.brand_score >= 40:
        brand_premium = 1.0
    else:
        brand_premium = 1.0 - (40 - farm.brand_score) * 0.005
    return base_revenue * max(brand_premium, 0.8)


def calculate_intensification_score(farm: Farm) -> int:
    """
    集约化综合评分 = 自动化评分 * 0.6 + 品牌评分 * 0.4
    同时考虑规模效应: 存栏万只以上加5分, 5万只以上加10分
    """
    base_score = farm.automation_score * 0.6 + farm.brand_score * 0.4

    if farm.stock_scale >= 50000:
        base_score += 10
    elif farm.stock_scale >= 10000:
        base_score += 5

    return int(min(base_score, 100))


def get_profit_level(profit_margin: float) -> str:
    """
    盈利水平分档:
    - S: 利润率 >= 30% (极高盈利)
    - A: 20% <= 利润率 < 30% (高盈利)
    - B: 10% <= 利润率 < 20% (中盈利)
    - C: 0% <= 利润率 < 10% (低盈利)
    - D: 利润率 < 0% (亏损)
    """
    if profit_margin >= 30:
        return "S"
    elif profit_margin >= 20:
        return "A"
    elif profit_margin >= 10:
        return "B"
    elif profit_margin >= 0:
        return "C"
    else:
        return "D"


def get_intensification_level(score: int) -> str:
    """
    集约化水平分档:
    - S: 评分 >= 85 (极高集约化)
    - A: 70 <= 评分 < 85 (高集约化)
    - B: 55 <= 评分 < 70 (中集约化)
    - C: 40 <= 评分 < 55 (低集约化)
    - D: 评分 < 40 (散户水平)
    """
    if score >= 85:
        return "S"
    elif score >= 70:
        return "A"
    elif score >= 55:
        return "B"
    elif score >= 40:
        return "C"
    else:
        return "D"


def get_overall_grade(profit_level: str, intensification_level: str) -> str:
    """
    综合评级: 双维度矩阵
    标杆场 = 盈利S/A + 集约化S/A
    """
    level_order = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}
    p = level_order[profit_level]
    i = level_order[intensification_level]

    if p >= 4 and i >= 4:
        return "标杆"
    elif p >= 3 and i >= 3:
        return "优质"
    elif p >= 2 and i >= 2:
        return "良好"
    elif p >= 2 or i >= 2:
        return "一般"
    else:
        return "待提升"


def is_benchmark_farm(profit_level: str, intensification_level: str) -> bool:
    """
    判断是否为标杆场: 盈利S/A 且 集约化S/A
    """
    return profit_level in ["S", "A"] and intensification_level in ["S", "A"]


def rate_farm(farm: Farm) -> RatingResult:
    """
    对养殖场进行综合评级
    """
    current_daily_egg = calculate_current_daily_egg(farm)
    feed_consumed = calculate_feed_consumption(farm, current_daily_egg)
    daily_cost = calculate_daily_cost(farm, feed_consumed)
    daily_revenue = calculate_daily_revenue(farm, current_daily_egg)

    daily_profit = daily_revenue - daily_cost
    profit_margin = (daily_profit / daily_revenue * 100) if daily_revenue > 0 else 0

    monthly_profit = daily_profit * 30
    annual_profit = daily_profit * 365

    intensification_score = calculate_intensification_score(farm)
    profit_level = get_profit_level(profit_margin)
    intensification_level = get_intensification_level(intensification_score)
    overall_grade = get_overall_grade(profit_level, intensification_level)
    benchmark = is_benchmark_farm(profit_level, intensification_level)

    return RatingResult(
        farm_id=farm.id,
        profit_level=profit_level,
        intensification_level=intensification_level,
        overall_grade=overall_grade,
        profit_margin=round(profit_margin, 2),
        daily_profit=round(daily_profit, 2),
        monthly_profit=round(monthly_profit, 2),
        annual_profit=round(annual_profit, 2),
        intensification_score=intensification_score,
        is_benchmark=1 if benchmark else 0,
    )


def advance_ramp_up_progress(farm: Farm, increment: float = 0.05) -> Farm:
    """
    推进爬坡进度 (模拟老母鸡淘汰后新鸡逐步开产)
    当爬坡进度达到1.0时，自动转为满负荷状态
    """
    if farm.production_status == ProductionStatus.RAMP_UP:
        farm.ramp_up_progress = min(farm.ramp_up_progress + increment, 1.0)
        if farm.ramp_up_progress >= 1.0:
            farm.production_status = ProductionStatus.FULL_LOAD
    return farm
