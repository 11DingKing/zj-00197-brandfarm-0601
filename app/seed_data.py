from app.models import Farm, ProductionStatus, ProductionRecord, RatingResult, RatingThreshold
from app.rating_service import (
    calculate_current_daily_egg,
    calculate_feed_consumption,
    rate_farm,
)
import random
from datetime import datetime, timedelta


def init_default_threshold(db):
    existing = db.query(RatingThreshold).first()
    if existing:
        return existing

    default_threshold = RatingThreshold(
        name="系统默认阈值配置",
        description="系统初始化时创建的默认阈值，基于行业标准",
        is_active=1,
        created_by="system",
        profit_s_min=30.0,
        profit_a_min=20.0,
        profit_b_min=10.0,
        profit_c_min=0.0,
        intensification_s_min=85,
        intensification_a_min=70,
        intensification_b_min=55,
        intensification_c_min=40,
        benchmark_profit_levels="S,A",
        benchmark_intensification_levels="S,A",
    )
    db.add(default_threshold)
    db.commit()
    db.refresh(default_threshold)
    print(f"已创建默认阈值配置: {default_threshold.name} (ID: {default_threshold.id})")
    return default_threshold


def generate_farm_data():
    """
    生成60家不同规模、不同品牌程度的养殖场数据
    涵盖:
    - 散户: 500-3000只
    - 小型场: 3000-10000只
    - 中型场: 10000-50000只
    - 大型场: 50000-200000只
    - 超大型: 200000只以上
    """

    farm_configs = [
        {
            "name_prefix": "品牌标杆",
            "count": 8,
            "stock_range": (50000, 300000),
            "auto_range": (80, 98),
            "brand_range": (80, 98),
            "price_range": (10.5, 12.5),
            "feed_range": (3.2, 3.8),
            "labor_per_10k": (800, 1200),
            "other_per_10k": (500, 800),
            "status_weights": {"full_load": 0.8, "ramp_up": 0.15, "production_cut": 0.05},
        },
        {
            "name_prefix": "优质品牌",
            "count": 12,
            "stock_range": (10000, 100000),
            "auto_range": (65, 88),
            "brand_range": (65, 88),
            "price_range": (9.8, 11.5),
            "feed_range": (3.3, 3.9),
            "labor_per_10k": (900, 1400),
            "other_per_10k": (400, 700),
            "status_weights": {"full_load": 0.65, "ramp_up": 0.25, "production_cut": 0.1},
        },
        {
            "name_prefix": "中型规模",
            "count": 15,
            "stock_range": (5000, 50000),
            "auto_range": (45, 75),
            "brand_range": (35, 70),
            "price_range": (9.0, 10.5),
            "feed_range": (3.4, 4.0),
            "labor_per_10k": (1000, 1600),
            "other_per_10k": (300, 600),
            "status_weights": {"full_load": 0.5, "ramp_up": 0.3, "production_cut": 0.2},
        },
        {
            "name_prefix": "小型家庭",
            "count": 15,
            "stock_range": (1000, 10000),
            "auto_range": (25, 55),
            "brand_range": (15, 45),
            "price_range": (8.2, 9.8),
            "feed_range": (3.5, 4.2),
            "labor_per_10k": (1200, 2000),
            "other_per_10k": (200, 500),
            "status_weights": {"full_load": 0.4, "ramp_up": 0.35, "production_cut": 0.25},
        },
        {
            "name_prefix": "散户养殖",
            "count": 10,
            "stock_range": (300, 3000),
            "auto_range": (10, 35),
            "brand_range": (5, 25),
            "price_range": (7.5, 9.0),
            "feed_range": (3.6, 4.5),
            "labor_per_10k": (1500, 2500),
            "other_per_10k": (100, 300),
            "status_weights": {"full_load": 0.35, "ramp_up": 0.35, "production_cut": 0.3},
        },
    ]

    locations = [
        "河北石家庄", "山东德州", "河南新乡", "江苏徐州", "辽宁朝阳",
        "湖北黄冈", "四川绵阳", "黑龙江绥化", "安徽阜阳", "山西运城",
        "陕西渭南", "吉林长春", "内蒙古赤峰", "云南昆明", "贵州遵义",
    ]

    farms = []
    farm_counter = 1

    for config in farm_configs:
        for i in range(config["count"]):
            stock = random.randint(config["stock_range"][0], config["stock_range"][1])

            daily_egg_base = stock * 0.045 * random.uniform(0.85, 1.0)

            automation_score = random.randint(config["auto_range"][0], config["auto_range"][1])
            brand_score = random.randint(config["brand_range"][0], config["brand_range"][1])

            r = random.random()
            cum = 0
            status = ProductionStatus.FULL_LOAD
            for s, w in config["status_weights"].items():
                cum += w
                if r <= cum:
                    if s == "full_load":
                        status = ProductionStatus.FULL_LOAD
                    elif s == "ramp_up":
                        status = ProductionStatus.RAMP_UP
                    else:
                        status = ProductionStatus.PRODUCTION_CUT
                    break

            ramp_up_progress = 0.0
            if status == ProductionStatus.RAMP_UP:
                ramp_up_progress = round(random.uniform(0.1, 0.9), 2)

            feed_cost = round(random.uniform(config["feed_range"][0], config["feed_range"][1]), 2)

            labor_per_10k = random.randint(config["labor_per_10k"][0], config["labor_per_10k"][1])
            labor_cost = round(stock / 10000 * labor_per_10k, 2)

            other_per_10k = random.randint(config["other_per_10k"][0], config["other_per_10k"][1])
            other_cost = round(stock / 10000 * other_per_10k, 2)

            sale_price = round(random.uniform(config["price_range"][0], config["price_range"][1]), 2)

            farm = Farm(
                name=f"{config['name_prefix']}{farm_counter:03d}号场",
                location=random.choice(locations),
                stock_scale=stock,
                daily_egg_base=round(daily_egg_base, 2),
                automation_score=automation_score,
                brand_score=brand_score,
                production_status=status,
                ramp_up_progress=ramp_up_progress,
                feed_cost_per_kg=feed_cost,
                labor_cost_per_day=labor_cost,
                other_cost_per_day=other_cost,
                egg_sale_price_per_kg=sale_price,
            )
            farms.append(farm)
            farm_counter += 1

    return farms


def generate_production_records(farms, days=30):
    """
    为每个养殖场生成历史生产记录
    """
    records = []
    base_date = datetime.now()

    for farm in farms:
        for day_offset in range(days, 0, -1):
            record_date = base_date - timedelta(days=day_offset)

            if farm.production_status == ProductionStatus.RAMP_UP:
                progress_at_day = max(0, farm.ramp_up_progress - day_offset * 0.02)
                ratio = 0.3 + 0.7 * progress_at_day
                daily_egg = farm.daily_egg_base * min(ratio, 1.0) * random.uniform(0.97, 1.03)
            elif farm.production_status == ProductionStatus.FULL_LOAD:
                daily_egg = farm.daily_egg_base * random.uniform(0.95, 1.05)
            else:
                daily_egg = farm.daily_egg_base * random.uniform(0.65, 0.85)

            feed_consumed = calculate_feed_consumption(farm, daily_egg) * random.uniform(0.95, 1.05)

            record = ProductionRecord(
                farm_id=farm.id,
                record_date=record_date,
                daily_egg_kg=round(daily_egg, 2),
                stock_count=farm.stock_scale + random.randint(-500, 500),
                feed_consumed_kg=round(feed_consumed, 2),
                notes="历史生产数据",
            )
            records.append(record)

    return records


def seed_database(db):
    """
    初始化数据库并填充模拟数据
    """
    threshold = init_default_threshold(db)

    existing = db.query(Farm).first()
    if existing:
        print("数据库已存在数据，跳过初始化")
        return

    farms = generate_farm_data()
    db.add_all(farms)
    db.commit()

    for farm in farms:
        db.refresh(farm)

    records = generate_production_records(farms)
    db.add_all(records)
    db.commit()

    ratings = []
    for farm in farms:
        rating = rate_farm(farm, threshold)
        ratings.append(rating)

    db.add_all(ratings)
    db.commit()

    print(f"初始化完成: {len(farms)}家养殖场, {len(records)}条生产记录, {len(ratings)}条评级结果")
