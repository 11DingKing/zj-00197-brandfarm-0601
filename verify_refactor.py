"""
重构验证脚本：对比重构前后每个养殖场的评级结果
确保所有分档、得分、榜单结果完全一致
"""

import sys
sys.path.insert(0, '/Users/huangding/Documents/SOLOCODE 3/0609/mbp/zj-00197-brandfarm-5')

from app.database import SessionLocal, engine, Base
from app.models import Farm, RatingResult, RatingThreshold
from app.rating_service import (
    rate_farm,
    calculate_intensification_score,
    get_profit_level,
    get_intensification_level,
    get_overall_grade,
    is_benchmark_farm,
    calculate_current_daily_egg,
    calculate_feed_consumption,
    calculate_daily_cost,
    calculate_daily_revenue,
    LEVEL_ORDER,
    GRADE_ORDER,
    weighted_avg_margin,
    calculate_grade_stats,
    build_farm_with_rating,
)
from collections import defaultdict


def get_active_threshold(db):
    return db.query(RatingThreshold).filter(RatingThreshold.is_active == 1).first()


def verify_core_algorithms():
    """验证核心算法函数输出一致性"""
    print("=" * 80)
    print("验证1: 核心算法函数一致性检查")
    print("=" * 80)
    
    db = SessionLocal()
    try:
        threshold = get_active_threshold(db)
        farms = db.query(Farm).all()
        
        errors = []
        
        for farm in farms:
            stored_rating = (
                db.query(RatingResult)
                .filter(RatingResult.farm_id == farm.id)
                .order_by(RatingResult.rating_date.desc())
                .first()
            )
            
            if not stored_rating:
                continue
            
            new_rating = rate_farm(farm, threshold)
            
            checks = [
                ("profit_level", stored_rating.profit_level, new_rating.profit_level),
                ("intensification_level", stored_rating.intensification_level, new_rating.intensification_level),
                ("overall_grade", stored_rating.overall_grade, new_rating.overall_grade),
                ("intensification_score", stored_rating.intensification_score, new_rating.intensification_score),
                ("profit_margin", stored_rating.profit_margin, new_rating.profit_margin),
                ("daily_profit", stored_rating.daily_profit, new_rating.daily_profit),
                ("daily_revenue", stored_rating.daily_revenue, new_rating.daily_revenue),
                ("monthly_profit", stored_rating.monthly_profit, new_rating.monthly_profit),
                ("annual_profit", stored_rating.annual_profit, new_rating.annual_profit),
                ("is_benchmark", stored_rating.is_benchmark, new_rating.is_benchmark),
            ]
            
            for field_name, old_val, new_val in checks:
                if old_val != new_val:
                    errors.append(
                        f"养殖场[{farm.name}] {field_name} 不一致: 原值={old_val}, 新值={new_val}"
                    )
        
        if errors:
            print(f"❌ 发现 {len(errors)} 个不一致:")
            for err in errors:
                print(f"  - {err}")
            return False
        else:
            print(f"✅ 所有 {len(farms)} 个养殖场的核心算法结果完全一致")
            return True
            
    finally:
        db.close()


def verify_grade_statistics():
    """验证等级统计计算一致性"""
    print("\n" + "=" * 80)
    print("验证2: 等级统计函数一致性检查")
    print("=" * 80)
    
    db = SessionLocal()
    try:
        ratings = db.query(RatingResult).all()
        
        grade_data = defaultdict(list)
        for rating in ratings:
            grade_data[rating.overall_grade].append(rating)
        
        errors = []
        
        for grade in GRADE_ORDER:
            if grade in grade_data and grade_data[grade]:
                grade_ratings = grade_data[grade]
                
                old_count = len(grade_ratings)
                old_total_revenue = sum(r.daily_revenue for r in grade_ratings)
                old_total_profit = sum(r.daily_profit for r in grade_ratings)
                old_avg_margin = round((old_total_profit / old_total_revenue) * 100, 2) if old_total_revenue > 0 else 0.0
                old_avg_daily_profit = round(sum(r.daily_profit for r in grade_ratings) / old_count, 2)
                old_avg_intensification = round(sum(r.intensification_score for r in grade_ratings) / old_count, 2)
                
                new_stats = calculate_grade_stats(grade, grade_ratings)
                
                checks = [
                    ("count", old_count, new_stats.count),
                    ("avg_profit_margin", old_avg_margin, new_stats.avg_profit_margin),
                    ("avg_daily_profit", old_avg_daily_profit, new_stats.avg_daily_profit),
                    ("avg_intensification_score", old_avg_intensification, new_stats.avg_intensification_score),
                ]
                
                for field_name, old_val, new_val in checks:
                    if old_val != new_val:
                        errors.append(
                            f"等级[{grade}] {field_name} 不一致: 原值={old_val}, 新值={new_val}"
                        )
        
        if errors:
            print(f"❌ 发现 {len(errors)} 个不一致:")
            for err in errors:
                print(f"  - {err}")
            return False
        else:
            print(f"✅ 所有等级的统计结果完全一致")
            return True
            
    finally:
        db.close()


def verify_weighted_avg_margin():
    """验证加权平均利润率计算一致性"""
    print("\n" + "=" * 80)
    print("验证3: 加权平均利润率函数一致性检查")
    print("=" * 80)
    
    db = SessionLocal()
    try:
        ratings = db.query(RatingResult).all()
        
        old_total_revenue = sum(r.daily_revenue for r in ratings)
        old_total_profit = sum(r.daily_profit for r in ratings)
        old_avg = round((old_total_profit / old_total_revenue) * 100, 2) if old_total_revenue > 0 else 0.0
        
        new_avg = weighted_avg_margin(ratings)
        
        if old_avg != new_avg:
            print(f"❌ 加权平均利润率不一致: 原值={old_avg}, 新值={new_avg}")
            return False
        else:
            print(f"✅ 加权平均利润率计算完全一致: {new_avg}%")
            return True
            
    finally:
        db.close()


def verify_level_order():
    """验证等级顺序常量"""
    print("\n" + "=" * 80)
    print("验证4: 等级顺序常量检查")
    print("=" * 80)
    
    expected_level_order = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}
    expected_grade_order = ["标杆", "优质", "良好", "一般", "待提升"]
    
    errors = []
    
    if LEVEL_ORDER != expected_level_order:
        errors.append(f"LEVEL_ORDER 不一致: 期望={expected_level_order}, 实际={LEVEL_ORDER}")
    
    if GRADE_ORDER != expected_grade_order:
        errors.append(f"GRADE_ORDER 不一致: 期望={expected_grade_order}, 实际={GRADE_ORDER}")
    
    if errors:
        for err in errors:
            print(f"❌ {err}")
        return False
    else:
        print(f"✅ 等级顺序常量完全正确")
        print(f"   LEVEL_ORDER: {LEVEL_ORDER}")
        print(f"   GRADE_ORDER: {GRADE_ORDER}")
        return True


def verify_build_farm_with_rating():
    """验证 build_farm_with_rating 函数一致性"""
    print("\n" + "=" * 80)
    print("验证5: build_farm_with_rating 函数一致性检查")
    print("=" * 80)
    
    db = SessionLocal()
    try:
        farms = db.query(Farm).all()
        errors = []
        
        for farm in farms:
            rating = (
                db.query(RatingResult)
                .filter(RatingResult.farm_id == farm.id)
                .order_by(RatingResult.rating_date.desc())
                .first()
            )
            
            old_current_egg = calculate_current_daily_egg(farm)
            old_feed = calculate_feed_consumption(farm, old_current_egg)
            old_daily_cost = calculate_daily_cost(farm, old_feed)
            old_daily_revenue = calculate_daily_revenue(farm, old_current_egg)
            
            result = build_farm_with_rating(farm, rating)
            
            checks = [
                ("current_daily_egg", round(old_current_egg, 2), result.current_daily_egg),
                ("daily_cost", round(old_daily_cost, 2), result.daily_cost),
                ("daily_revenue", round(old_daily_revenue, 2), result.daily_revenue),
            ]
            
            for field_name, old_val, new_val in checks:
                if old_val != new_val:
                    errors.append(
                        f"养殖场[{farm.name}] {field_name} 不一致: 原值={old_val}, 新值={new_val}"
                    )
        
        if errors:
            print(f"❌ 发现 {len(errors)} 个不一致:")
            for err in errors:
                print(f"  - {err}")
            return False
        else:
            print(f"✅ 所有 {len(farms)} 个养殖场的 build_farm_with_rating 结果完全一致")
            return True
            
    finally:
        db.close()


def verify_ranking_sort_order():
    """验证榜单排序逻辑一致性"""
    print("\n" + "=" * 80)
    print("验证6: 榜单排序逻辑一致性检查")
    print("=" * 80)
    
    db = SessionLocal()
    try:
        ratings = db.query(RatingResult).all()
        
        level_order = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}
        
        old_sorted = sorted(
            ratings,
            key=lambda x: (
                -level_order.get(x.profit_level, 0),
                -level_order.get(x.intensification_level, 0),
                -x.daily_profit,
            )
        )
        
        new_sorted = sorted(
            ratings,
            key=lambda x: (
                -LEVEL_ORDER.get(x.profit_level, 0),
                -LEVEL_ORDER.get(x.intensification_level, 0),
                -x.daily_profit,
            )
        )
        
        old_ids = [r.farm_id for r in old_sorted]
        new_ids = [r.farm_id for r in new_sorted]
        
        if old_ids != new_ids:
            print(f"❌ 排序结果不一致")
            return False
        else:
            print(f"✅ 榜单排序逻辑完全一致")
            return True
            
    finally:
        db.close()


def main():
    print("\n" + "🚀" * 40)
    print("开始重构验证 - 确保所有场的档位和重构前完全一致")
    print("🚀" * 40 + "\n")
    
    results = []
    
    results.append(("核心算法函数", verify_core_algorithms()))
    results.append(("等级统计函数", verify_grade_statistics()))
    results.append(("加权平均利润率", verify_weighted_avg_margin()))
    results.append(("等级顺序常量", verify_level_order()))
    results.append(("build_farm_with_rating", verify_build_farm_with_rating()))
    results.append(("榜单排序逻辑", verify_ranking_sort_order()))
    
    print("\n" + "=" * 80)
    print("验证总结")
    print("=" * 80)
    
    all_passed = True
    for name, passed in results:
        status = "✅ 通过" if passed else "❌ 失败"
        print(f"  {name}: {status}")
        if not passed:
            all_passed = False
    
    print("\n" + "=" * 80)
    if all_passed:
        print("🎉 所有验证通过！重构后结果与重构前完全一致")
    else:
        print("⚠️  部分验证失败，请检查上述错误")
    print("=" * 80 + "\n")
    
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
