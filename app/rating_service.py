from app.models import Farm, ProductionStatus, RatingResult, RatingThreshold
from datetime import datetime
from typing import Optional, Tuple, List
from app.schemas import GradeStats, FarmWithRating


LEVEL_ORDER = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}

GRADE_ORDER = ["标杆", "优质", "良好", "一般", "待提升"]


def get_level_order_value(level: str) -> int:
    return LEVEL_ORDER.get(level, 0)


def weighted_avg_margin(ratings: List[RatingResult]) -> float:
    total_revenue = sum(r.daily_revenue for r in ratings)
    if total_revenue == 0:
        return 0.0
    total_profit = sum(r.daily_profit for r in ratings)
    return round((total_profit / total_revenue) * 100, 2)


def calculate_grade_stats(grade: str, ratings: List[RatingResult]) -> GradeStats:
    count = len(ratings)
    avg_margin = weighted_avg_margin(ratings)
    avg_daily_profit = round(sum(r.daily_profit for r in ratings) / count, 2)
    avg_intensification = round(
        sum(r.intensification_score for r in ratings) / count, 2
    )
    return GradeStats(
        grade=grade,
        count=count,
        avg_profit_margin=avg_margin,
        avg_daily_profit=avg_daily_profit,
        avg_intensification_score=avg_intensification,
    )


def build_farm_with_rating(farm: Farm, rating: Optional[RatingResult] = None) -> FarmWithRating:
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


def calculate_current_daily_egg(farm: Farm) -> float:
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
    efficiency = 1.0 + (farm.automation_score - 50) * 0.003
    feed_ratio = 2.2 / max(efficiency, 0.7)
    return daily_egg_kg * feed_ratio


def calculate_daily_cost(farm: Farm, feed_consumed_kg: float) -> float:
    feed_cost = feed_consumed_kg * farm.feed_cost_per_kg

    cost_efficiency = 1.0 + (farm.automation_score - 50) * 0.004
    labor_cost = farm.labor_cost_per_day / max(cost_efficiency, 0.6)
    other_cost = farm.other_cost_per_day / max(cost_efficiency, 0.7)

    return feed_cost + labor_cost + other_cost


def calculate_daily_revenue(farm: Farm, daily_egg_kg: float) -> float:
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
    base_score = farm.automation_score * 0.6 + farm.brand_score * 0.4

    if farm.stock_scale >= 50000:
        base_score += 10
    elif farm.stock_scale >= 10000:
        base_score += 5

    return int(min(base_score, 100))


def get_profit_level(
    profit_margin: float,
    threshold: Optional[RatingThreshold] = None
) -> str:
    if threshold:
        s_min = threshold.profit_s_min
        a_min = threshold.profit_a_min
        b_min = threshold.profit_b_min
        c_min = threshold.profit_c_min
    else:
        s_min = 30.0
        a_min = 20.0
        b_min = 10.0
        c_min = 0.0

    if profit_margin >= s_min:
        return "S"
    elif profit_margin >= a_min:
        return "A"
    elif profit_margin >= b_min:
        return "B"
    elif profit_margin >= c_min:
        return "C"
    else:
        return "D"


def get_intensification_level(
    score: int,
    threshold: Optional[RatingThreshold] = None
) -> str:
    if threshold:
        s_min = threshold.intensification_s_min
        a_min = threshold.intensification_a_min
        b_min = threshold.intensification_b_min
        c_min = threshold.intensification_c_min
    else:
        s_min = 85
        a_min = 70
        b_min = 55
        c_min = 40

    if score >= s_min:
        return "S"
    elif score >= a_min:
        return "A"
    elif score >= b_min:
        return "B"
    elif score >= c_min:
        return "C"
    else:
        return "D"


def get_overall_grade(profit_level: str, intensification_level: str) -> str:
    p = LEVEL_ORDER[profit_level]
    i = LEVEL_ORDER[intensification_level]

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


def is_benchmark_farm(
    profit_level: str,
    intensification_level: str,
    threshold: Optional[RatingThreshold] = None
) -> bool:
    if threshold:
        profit_levels = [x.strip() for x in threshold.benchmark_profit_levels.split(",")]
        intensification_levels = [x.strip() for x in threshold.benchmark_intensification_levels.split(",")]
    else:
        profit_levels = ["S", "A"]
        intensification_levels = ["S", "A"]

    return profit_level in profit_levels and intensification_level in intensification_levels


def generate_benchmark_reason(
    farm: Farm,
    profit_margin: float,
    profit_level: str,
    intensification_score: int,
    intensification_level: str,
    daily_profit: float
) -> str:
    reasons = []

    reasons.append(f"盈利等级{profit_level}级，利润率{profit_margin:.2f}%")

    scale_desc = ""
    if farm.stock_scale >= 200000:
        scale_desc = "超大型规模"
    elif farm.stock_scale >= 50000:
        scale_desc = "大型规模"
    elif farm.stock_scale >= 10000:
        scale_desc = "中型规模"
    elif farm.stock_scale >= 3000:
        scale_desc = "小型规模"
    else:
        scale_desc = "散户规模"
    reasons.append(f"集约化等级{intensification_level}级，综合评分{intensification_score}分")

    reasons.append(f"日盈利约{daily_profit:.0f}元")

    highlights = []
    if farm.automation_score >= 80:
        highlights.append(f"自动化水平高({farm.automation_score}分)")
    if farm.brand_score >= 80:
        highlights.append(f"品牌溢价能力强({farm.brand_score}分)")
    if profit_margin >= 30:
        highlights.append("盈利能力极强")
    elif profit_margin >= 20:
        highlights.append("盈利能力优秀")
    if farm.stock_scale >= 50000:
        highlights.append(f"规模效应显著({farm.stock_scale}只存栏)")

    if highlights:
        reasons.append("亮点：" + "、".join(highlights))

    return "；".join(reasons)


def rate_farm(
    farm: Farm,
    threshold: Optional[RatingThreshold] = None
) -> RatingResult:
    current_daily_egg = calculate_current_daily_egg(farm)
    feed_consumed = calculate_feed_consumption(farm, current_daily_egg)
    daily_cost = calculate_daily_cost(farm, feed_consumed)
    daily_revenue = calculate_daily_revenue(farm, current_daily_egg)

    daily_profit = daily_revenue - daily_cost
    profit_margin = (daily_profit / daily_revenue * 100) if daily_revenue > 0 else 0

    monthly_profit = daily_profit * 30
    annual_profit = daily_profit * 365

    intensification_score = calculate_intensification_score(farm)
    profit_level = get_profit_level(profit_margin, threshold)
    intensification_level = get_intensification_level(intensification_score, threshold)
    overall_grade = get_overall_grade(profit_level, intensification_level)
    benchmark = is_benchmark_farm(profit_level, intensification_level, threshold)

    result = RatingResult(
        farm_id=farm.id,
        profit_level=profit_level,
        intensification_level=intensification_level,
        overall_grade=overall_grade,
        daily_revenue=round(daily_revenue, 2),
        profit_margin=round(profit_margin, 2),
        daily_profit=round(daily_profit, 2),
        monthly_profit=round(monthly_profit, 2),
        annual_profit=round(annual_profit, 2),
        intensification_score=intensification_score,
        is_benchmark=1 if benchmark else 0,
    )

    if threshold:
        result.threshold_config_id = threshold.id

    return result


def get_scale_category(stock_scale: int) -> str:
    if stock_scale >= 200000:
        return "超大型"
    elif stock_scale >= 50000:
        return "大型"
    elif stock_scale >= 10000:
        return "中型"
    elif stock_scale >= 3000:
        return "小型"
    else:
        return "散户"


def advance_ramp_up_progress(farm: Farm, increment: float = 0.05) -> Farm:
    if farm.production_status == ProductionStatus.RAMP_UP:
        farm.ramp_up_progress = min(farm.ramp_up_progress + increment, 1.0)
        if farm.ramp_up_progress >= 1.0:
            farm.production_status = ProductionStatus.FULL_LOAD
    return farm
