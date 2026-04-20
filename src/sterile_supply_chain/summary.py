"""
复用器械再处理时间缺口监控 - 统计分析摘要模块
按月/周/日统计违规趋势、按科室/器械包类型统计违规分布、计算环比/同比变化
"""

from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple, Set
from collections import defaultdict
from datetime import datetime

from .models import ProcessedBatch, ViolationType
from .validator import ViolationDetail, validate_all_batches
from .config import ProcessingConfig


@dataclass
class ViolationTrendPoint:
    """单个月/周统计点"""
    period: str  # 格式：YYYY-MM 或 YYYY-Wxx
    period_start: datetime
    period_end: datetime
    total_violations: int
    violation_counts: Dict[str, int]  # 各类型违规次数


@dataclass
class DepartmentViolationStats:
    """科室/手术间违规统计"""
    department: str  # 手术间编号
    total_violations: int
    violation_rate: float  # 违规率
    top_violation_types: List[Tuple[str, int]]  # TOP违规类型 [(类型, 次数), ...]


@dataclass
class BatchTypeViolationStats:
    """器械包类型违规统计"""
    batch_type: str  # 大器械/小器械/内镜
    total_batches: int
    violating_batches: int
    violation_rate: float
    top_violation_types: List[Tuple[str, int]]


@dataclass
class OverallStats:
    """总体统计"""
    total_batches: int
    violating_batches: int
    compliance_rate: float  # 合规率
    total_violations: int
    avg_processing_time_minutes: float
    avg_violations_per_batch: float
    critical_violation_count: int  # 严重程度>=5的违规数


def violation_trend(batches: List[ProcessedBatch],
                    config: ProcessingConfig,
                    period: str = "month") -> List[ViolationTrendPoint]:
    """
    按月或周统计各违规类型次数，生成趋势数据

    Args:
        batches: ProcessedBatch 列表
        config: 处理配置
        period: 统计周期，"month" 或 "week"

    Returns:
        按时间排序的违规趋势列表
    """
    # 先获取所有违规
    all_violations = validate_all_batches(batches, config)

    if not all_violations:
        return []

    # 按时间段分组
    trends: Dict[str, List[ViolationDetail]] = defaultdict(list)

    for v in all_violations:
        # 从 batch_id 获取时间信息
        batch = next((b for b in batches if b.batch_id == v.batch_id), None)
        if batch and batch.cssd_record and batch.cssd_record.issue_time:
            issue_time = batch.cssd_record.issue_time
            if period == "month":
                period_key = issue_time.strftime("%Y-%m")
            else:  # week
                # 获取年内第几周
                week_num = issue_time.isocalendar()[1]
                period_key = f"{issue_time.year}-W{week_num:02d}"
            trends[period_key].append(v)

    # 构建趋势点列表
    trend_points = []
    for period_key in sorted(trends.keys()):
        violations = trends[period_key]
        # 计算时间段起止
        if period == "month":
            year, month = map(int, period_key.split("-"))
            period_start = datetime(year, month, 1)
            # 下个月第一天减一天
            if month == 12:
                period_end = datetime(year + 1, 1, 1)
            else:
                period_end = datetime(year, month + 1, 1)
        else:
            parts = period_key.split("-W")
            year = int(parts[0])
            week = int(parts[1])
            period_start = datetime.strptime(f"{year}-{week}-1", "%Y-%W-%w")
            period_end = datetime.strptime(f"{year}-{week}-7", "%Y-%W-%w")

        # 统计各类型次数
        type_counts: Dict[str, int] = defaultdict(int)
        for v in violations:
            type_counts[v.violation_type.value] += 1

        trend_points.append(ViolationTrendPoint(
            period=period_key,
            period_start=period_start,
            period_end=period_end,
            total_violations=len(violations),
            violation_counts=dict(type_counts),
        ))

    return trend_points


def violation_by_department(batches: List[ProcessedBatch],
                             config: ProcessingConfig) -> List[DepartmentViolationStats]:
    """
    按手术间/科室统计违规分布

    Args:
        batches: ProcessedBatch 列表
        config: 处理配置

    Returns:
        各手术间违规统计列表，按违规率降序
    """
    all_violations = validate_all_batches(batches, config)

    # 按手术间分组违规
    dept_violations: Dict[str, List[ViolationDetail]] = defaultdict(list)
    # 按手术间分组总批次
    dept_batches: Dict[str, int] = defaultdict(int)

    for batch in batches:
        # 收集该批次涉及的所有手术间
        rooms = set()
        if batch.previous_surgery and batch.previous_surgery.surgery_room:
            rooms.add(batch.previous_surgery.surgery_room)
        if batch.current_surgery and batch.current_surgery.surgery_room:
            rooms.add(batch.current_surgery.surgery_room)

        for room in rooms:
            dept_batches[room] += 1

        # 收集该批次的违规
        batch_violations = [v for v in all_violations if v.batch_id == batch.batch_id]
        for room in rooms:
            dept_violations[room].extend(batch_violations)

    # 构建统计结果
    stats = []
    for dept, violations in dept_violations.items():
        total_batches = dept_batches.get(dept, 0)
        if total_batches == 0:
            continue

        # 各类型计数
        type_counts: Dict[str, int] = defaultdict(int)
        for v in violations:
            type_counts[v.violation_type.value] += 1

        # TOP 违规类型
        top_types = sorted(type_counts.items(), key=lambda x: x[1], reverse=True)[:5]

        stats.append(DepartmentViolationStats(
            department=dept,
            total_violations=len(violations),
            violation_rate=round(len(violations) / total_batches, 4),
            top_violation_types=top_types,
        ))

    # 按违规率降序
    stats.sort(key=lambda x: x.violation_rate, reverse=True)
    return stats


def violation_by_batch_type(batches: List[ProcessedBatch],
                              config: ProcessingConfig) -> List[BatchTypeViolationStats]:
    """
    按器械包类型（大器械/小器械/内镜）统计违规

    器械包类型根据 CSSDRecord.item_count 推断：
    - 大器械包：item_count >= 10
    - 小器械包：1 <= item_count < 10
    - 内镜：item_count = 0 或special标记

    Args:
        batches: ProcessedBatch 列表
        config: 处理配置

    Returns:
        各器械包类型违规统计列表
    """
    all_violations = validate_all_batches(batches, config)

    # 按器械包类型分组
    type_violations: Dict[str, List[ViolationDetail]] = defaultdict(list)
    type_total_batches: Dict[str, int] = defaultdict(int)
    type_violating_batches: Dict[str, Set[str]] = defaultdict(set)

    for batch in batches:
        # 判断器械包类型
        item_count = batch.cssd_record.item_count if batch.cssd_record else 0
        if item_count == 0:
            batch_type = "内镜"
        elif item_count < 10:
            batch_type = "小器械"
        else:
            batch_type = "大器械"

        type_total_batches[batch_type] += 1

        # 检查该批次是否有违规
        batch_has_violation = any(v.batch_id == batch.batch_id for v in all_violations)
        if batch_has_violation:
            type_violating_batches[batch_type].add(batch.batch_id)

        # 收集违规
        for v in all_violations:
            if v.batch_id == batch.batch_id:
                type_violations[batch_type].append(v)

    # 构建统计结果
    stats = []
    for batch_type in ["大器械", "小器械", "内镜"]:
        violations = type_violations.get(batch_type, [])
        total = type_total_batches.get(batch_type, 0)
        violating = len(type_violating_batches.get(batch_type, set()))

        if total == 0:
            continue

        # 各类型计数
        type_counts: Dict[str, int] = defaultdict(int)
        for v in violations:
            type_counts[v.violation_type.value] += 1

        # TOP 违规类型
        top_types = sorted(type_counts.items(), key=lambda x: x[1], reverse=True)[:5]

        stats.append(BatchTypeViolationStats(
            batch_type=batch_type,
            total_batches=total,
            violating_batches=violating,
            violation_rate=round(violating / total, 4),
            top_violation_types=top_types,
        ))

    return stats


def overall_stats(batches: List[ProcessedBatch],
                  config: ProcessingConfig) -> OverallStats:
    """
    返回总体统计

    Args:
        batches: ProcessedBatch 列表
        config: 处理配置

    Returns:
        总体统计对象
    """
    total_batches = len(batches)
    if total_batches == 0:
        return OverallStats(
            total_batches=0,
            violating_batches=0,
            compliance_rate=0.0,
            total_violations=0,
            avg_processing_time_minutes=0.0,
            avg_violations_per_batch=0.0,
            critical_violation_count=0,
        )

    all_violations = validate_all_batches(batches, config)

    # 有违规的批次数
    violating_batch_ids = set(v.batch_id for v in all_violations)
    violating_batches = len(violating_batch_ids)

    # 总体合规率
    compliance_rate = round((total_batches - violating_batches) / total_batches, 4)

    # 平均处理时长
    processing_times = [
        b.total_processing_time
        for b in batches
        if b.total_processing_time is not None
    ]
    avg_processing_time = sum(processing_times) / len(processing_times) if processing_times else 0.0

    # 平均每批次违规数
    avg_violations = len(all_violations) / total_batches if total_batches > 0 else 0.0

    # 严重违规数（严重程度 >= 5）
    critical_count = sum(1 for v in all_violations if v.severity >= 5)

    return OverallStats(
        total_batches=total_batches,
        violating_batches=violating_batches,
        compliance_rate=compliance_rate,
        total_violations=len(all_violations),
        avg_processing_time_minutes=round(avg_processing_time, 2),
        avg_violations_per_batch=round(avg_violations, 2),
        critical_violation_count=critical_count,
    )


def generate_summary_text(batches: List[ProcessedBatch],
                          config: ProcessingConfig,
                          period: str = "month") -> str:
    """
    生成文本格式统计摘要（用于CLI输出）

    Args:
        batches: ProcessedBatch 列表
        config: 处理配置
        period: 趋势统计周期

    Returns:
        格式化的文本摘要
    """
    lines = []
    lines.append("=" * 60)
    lines.append("复用器械再处理合规性统计摘要")
    lines.append("=" * 60)

    # 总体统计
    overall = overall_stats(batches, config)
    lines.append(f"\n【总体概况】")
    lines.append(f"  总分析批次数：{overall.total_batches}")
    lines.append(f"  违规批次数量：{overall.violating_batches}")
    lines.append(f"  总体合规率：{overall.compliance_rate * 100:.2f}%")
    lines.append(f"  违规条目总数：{overall.total_violations}")
    lines.append(f"  平均处理时长：{overall.avg_processing_time_minutes:.1f} 分钟")
    lines.append(f"  严重违规数（≥5级）：{overall.critical_violation_count}")

    # 按科室统计
    dept_stats = violation_by_department(batches, config)
    if dept_stats:
        lines.append(f"\n【手术间违规分布】（按违规率降序）")
        for dept in dept_stats[:10]:  # 只显示TOP10
            lines.append(f"  手术间 {dept.department}: 违规 {dept.total_violations} 条, "
                        f"违规率 {dept.violation_rate * 100:.2f}%")

    # 按器械包类型统计
    type_stats = violation_by_batch_type(batches, config)
    if type_stats:
        lines.append(f"\n【器械包类型违规分布】")
        for bt in type_stats:
            lines.append(f"  {bt.batch_type}: 总批次 {bt.total_batches}, "
                        f"违规批次 {bt.violating_batches}, "
                        f"违规率 {bt.violation_rate * 100:.2f}%")

    # 趋势数据
    trend = violation_trend(batches, config, period)
    if trend:
        lines.append(f"\n【违规趋势】（按{period}统计）")
        for tp in trend[-6:]:  # 最近6个周期
            lines.append(f"  {tp.period}: 违规 {tp.total_violations} 条")

    lines.append("\n" + "=" * 60)
    return "\n".join(lines)


def generate_summary_dict(batches: List[ProcessedBatch],
                          config: ProcessingConfig,
                          period: str = "month") -> Dict:
    """
    生成字典格式统计摘要（用于Web API响应）

    Args:
        batches: ProcessedBatch 列表
        config: 处理配置
        period: 趋势统计周期

    Returns:
        统计摘要字典
    """
    overall = overall_stats(batches, config)
    dept_stats = violation_by_department(batches, config)
    type_stats = violation_by_batch_type(batches, config)
    trend = violation_trend(batches, config, period)

    return {
        "generated_at": datetime.now().isoformat(),
        "period_type": period,
        "overall": {
            "total_batches": overall.total_batches,
            "violating_batches": overall.violating_batches,
            "compliance_rate": overall.compliance_rate,
            "total_violations": overall.total_violations,
            "avg_processing_time_minutes": overall.avg_processing_time_minutes,
            "avg_violations_per_batch": overall.avg_violations_per_batch,
            "critical_violation_count": overall.critical_violation_count,
        },
        "by_department": [
            {
                "department": d.department,
                "total_violations": d.total_violations,
                "violation_rate": d.violation_rate,
                "top_violation_types": [{"type": t[0], "count": t[1]} for t in d.top_violation_types],
            }
            for d in dept_stats
        ],
        "by_batch_type": [
            {
                "batch_type": bt.batch_type,
                "total_batches": bt.total_batches,
                "violating_batches": bt.violating_batches,
                "violation_rate": bt.violation_rate,
                "top_violation_types": [{"type": t[0], "count": t[1]} for t in bt.top_violation_types],
            }
            for bt in type_stats
        ],
        "trend": [
            {
                "period": tp.period,
                "total_violations": tp.total_violations,
                "violation_counts": tp.violation_counts,
            }
            for tp in trend
        ],
    }


def get_violation_trend_series(batches: List[ProcessedBatch],
                               config: ProcessingConfig,
                               period: str = "month") -> Dict:
    """
    返回符合 ECharts series 格式的月度违规次数时间序列

    Args:
        batches: ProcessedBatch 列表
        config: 处理配置
        period: 统计周期

    Returns:
        ECharts 格式的趋势数据
    """
    trend = violation_trend(batches, config, period)

    if not trend:
        return {
            "xAxis_data": [],
            "series_data": [],
            "violation_types": [],
        }

    # 收集所有违规类型
    all_types = set()
    for tp in trend:
        all_types.update(tp.violation_counts.keys())

    # 构建 series
    series = []
    for vtype in sorted(all_types):
        series.append({
            "name": ViolationType[vtype].description if vtype in ViolationType._value2member_map_ else vtype,
            "type": "line",
            "data": [tp.violation_counts.get(vtype, 0) for tp in trend],
        })

    return {
        "xAxis_data": [tp.period for tp in trend],
        "series_data": series,
        "violation_types": list(all_types),
    }
