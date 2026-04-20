"""
复用器械再处理时间缺口监控 - 违规检测引擎
遍历 ProcessedBatch 列表，对每个批次执行违规检测
"""

import logging
from dataclasses import dataclass
from typing import List, Dict, Optional
from collections import defaultdict

from .models import ProcessedBatch, ViolationType, CSSDRecord
from .config import ProcessingConfig
from .time_utils import (
    calculate_duration_minutes,
    calculate_total_processing_time,
)

# 获取日志器
logger = logging.getLogger("sterile_supply_chain")


@dataclass
class ViolationDetail:
    """
    违规明细
    """
    batch_id: str
    violation_type: ViolationType
    description: str
    actual_value: Optional[float]
    threshold: Optional[float]
    unit: str
    severity: int

    def to_dict(self) -> Dict:
        """转换为字典格式"""
        return {
            'batch_id': self.batch_id,
            'violation_type': self.violation_type.value,
            'description': self.description,
            'actual_value': self.actual_value,
            'threshold': self.threshold,
            'unit': self.unit,
            'severity': self.severity,
        }


def validate_batch(batch: ProcessedBatch, config: ProcessingConfig) -> List[ViolationDetail]:
    """
    对单个批次进行违规检测

    Args:
        batch: 关联后的完整批次记录
        config: 处理配置

    Returns:
        违规明细列表
    """
    violations: List[ViolationDetail] = []

    if batch.cssd_record is None:
        return violations

    record = batch.cssd_record

    # 1. 回收到清洗等待超时
    if record.recovery_time is not None and record.clean_start_time is not None:
        interval = calculate_duration_minutes(record.recovery_time, record.clean_start_time)
        if interval is not None and interval > config.recovery_to_clean_max:
            violations.append(ViolationDetail(
                batch_id=batch.batch_id,
                violation_type=ViolationType.RECOVERY_TO_CLEAN_DELAY,
                description=f"回收到清洗等待时间{interval:.1f}分钟，超过阈值{config.recovery_to_clean_max}分钟",
                actual_value=interval,
                threshold=config.recovery_to_clean_max,
                unit="分钟",
                severity=ViolationType.RECOVERY_TO_CLEAN_DELAY.severity,
            ))

    # 2. 清洗时间不足
    if record.clean_start_time is not None and record.clean_end_time is not None:
        duration = calculate_duration_minutes(record.clean_start_time, record.clean_end_time)
        if duration is not None and duration < config.clean_min:
            violations.append(ViolationDetail(
                batch_id=batch.batch_id,
                violation_type=ViolationType.CLEAN_TIME_SHORT,
                description=f"清洗时间{duration:.1f}分钟，低于最低要求{config.clean_min}分钟",
                actual_value=duration,
                threshold=config.clean_min,
                unit="分钟",
                severity=ViolationType.CLEAN_TIME_SHORT.severity,
            ))

    # 3. 消毒时间不足
    if record.disinfect_start_time is not None and record.disinfect_end_time is not None:
        duration = calculate_duration_minutes(record.disinfect_start_time, record.disinfect_end_time)
        if duration is not None and duration < config.disinfect_min:
            violations.append(ViolationDetail(
                batch_id=batch.batch_id,
                violation_type=ViolationType.DISINFECT_TIME_SHORT,
                description=f"消毒时间{duration:.1f}分钟，低于最低要求{config.disinfect_min}分钟",
                actual_value=duration,
                threshold=config.disinfect_min,
                unit="分钟",
                severity=ViolationType.DISINFECT_TIME_SHORT.severity,
            ))

    # 4. 灭菌时间不足
    if record.sterilize_start_time is not None and record.sterilize_end_time is not None:
        duration = calculate_duration_minutes(record.sterilize_start_time, record.sterilize_end_time)
        if duration is not None and duration < config.sterilize_min:
            violations.append(ViolationDetail(
                batch_id=batch.batch_id,
                violation_type=ViolationType.STERILIZE_TIME_SHORT,
                description=f"灭菌时间{duration:.1f}分钟，低于最低要求{config.sterilize_min}分钟",
                actual_value=duration,
                threshold=config.sterilize_min,
                unit="分钟",
                severity=ViolationType.STERILIZE_TIME_SHORT.severity,
            ))

    # 5. 干燥时间不足
    if record.dry_start_time is not None and record.dry_end_time is not None:
        duration = calculate_duration_minutes(record.dry_start_time, record.dry_end_time)
        if duration is not None and duration < config.dry_min:
            violations.append(ViolationDetail(
                batch_id=batch.batch_id,
                violation_type=ViolationType.DRY_TIME_SHORT,
                description=f"干燥时间{duration:.1f}分钟，低于最低要求{config.dry_min}分钟",
                actual_value=duration,
                threshold=config.dry_min,
                unit="分钟",
                severity=ViolationType.DRY_TIME_SHORT.severity,
            ))

    # 6. 总处理时间不足
    total_time = batch.total_processing_time
    if total_time is None:
        total_time = calculate_total_processing_time(record)
    if total_time is not None and total_time < config.total_process_min:
        violations.append(ViolationDetail(
            batch_id=batch.batch_id,
            violation_type=ViolationType.TOTAL_TIME_SHORT,
            description=f"总处理时间{total_time:.1f}分钟，低于最低要求{config.total_process_min}分钟",
            actual_value=total_time,
            threshold=config.total_process_min,
            unit="分钟",
            severity=ViolationType.TOTAL_TIME_SHORT.severity,
        ))

    # 7. 灭菌温度不达标
    if record.sterilize_temp is not None and record.sterilize_temp < config.sterilize_temp_min:
        violations.append(ViolationDetail(
            batch_id=batch.batch_id,
            violation_type=ViolationType.STERILIZE_TEMP_LOW,
            description=f"灭菌温度{record.sterilize_temp}℃，低于标准{config.sterilize_temp_min}℃",
            actual_value=record.sterilize_temp,
            threshold=config.sterilize_temp_min,
            unit="℃",
            severity=ViolationType.STERILIZE_TEMP_LOW.severity,
        ))

    # 8. 灭菌压力不达标
    if record.sterilize_pressure is not None and record.sterilize_pressure < config.sterilize_pressure_min:
        violations.append(ViolationDetail(
            batch_id=batch.batch_id,
            violation_type=ViolationType.STERILIZE_PRESSURE_LOW,
            description=f"灭菌压力{record.sterilize_pressure}MPa，低于标准{config.sterilize_pressure_min}MPa",
            actual_value=record.sterilize_pressure,
            threshold=config.sterilize_pressure_min,
            unit="MPa",
            severity=ViolationType.STERILIZE_PRESSURE_LOW.severity,
        ))

    return violations


def validate_all_batches(batches: List[ProcessedBatch],
                         config: ProcessingConfig) -> List[ViolationDetail]:
    """
    对所有批次进行违规检测

    Args:
        batches: ProcessedBatch 列表
        config: 处理配置

    Returns:
        所有违规明细列表
    """
    all_violations: List[ViolationDetail] = []

    for batch in batches:
        violations = validate_batch(batch, config)
        all_violations.extend(violations)

    # 记录分析结果
    batches_with_violations = len(set(v.batch_id for v in all_violations))
    violation_by_type: Dict[str, int] = defaultdict(int)
    for v in all_violations:
        violation_by_type[v.violation_type.value] += 1

    logger.info(
        f"[validator] 分析完成: 总批次={len(batches)}, "
        f"违规批次={batches_with_violations}, "
        f"违规条目={len(all_violations)}"
    )
    if violation_by_type:
        type_str = ", ".join(f"{k}={v}" for k, v in violation_by_type.items())
        logger.debug(f"[validator] 违规类型分布: {type_str}")

    return all_violations


def get_violations_by_type(violations: List[ViolationDetail],
                           violation_type: ViolationType) -> List[ViolationDetail]:
    """
    按违规类型过滤

    Args:
        violations: 违规明细列表
        violation_type: 要过滤的违规类型

    Returns:
        指定类型的违规明细列表
    """
    return [v for v in violations if v.violation_type == violation_type]


def sort_violations_by_severity(violations: List[ViolationDetail],
                                 reverse: bool = True) -> List[ViolationDetail]:
    """
    按严重程度排序

    排序规则（从高到低）：
    - TOTAL_TIME_SHORT (severity=5)
    - STERILIZE_TEMP_LOW (severity=6)
    - STERILIZE_PRESSURE_LOW (severity=6)
    - STERILIZE_TIME_SHORT (severity=4)
    - CLEAN_TIME_SHORT (severity=3)
    - DISINFECT_TIME_SHORT (severity=3)
    - RECOVERY_TO_CLEAN_DELAY (severity=2)
    - DRY_TIME_SHORT (severity=2)

    Args:
        violations: 违规明细列表
        reverse: 是否降序排序（默认 True，高严重程度在前）

    Returns:
        排序后的违规明细列表
    """
    return sorted(violations, key=lambda v: v.severity, reverse=reverse)


def violation_summary(violations: List[ViolationDetail]) -> Dict:
    """
    违规汇总统计

    Args:
        violations: 违规明细列表

    Returns:
        汇总统计字典，包含：
        - total_violations: 违规总条数
        - total_batches_with_violations: 涉及违规的批次数量
        - violation_type_counts: 各违规类型的次数
        - violation_type_percentages: 各违规类型占比
        - severity_distribution: 严重程度分布
    """
    if not violations:
        return {
            'total_violations': 0,
            'total_batches_with_violations': 0,
            'violation_type_counts': {},
            'violation_type_percentages': {},
            'severity_distribution': {},
        }

    # 各类型计数
    type_counts: Dict[str, int] = defaultdict(int)
    for v in violations:
        type_counts[v.violation_type.value] += 1

    # 严重程度分布
    severity_counts: Dict[int, int] = defaultdict(int)
    for v in violations:
        severity_counts[v.severity] += 1

    # 涉及违规的批次数量
    batches_with_violations = len(set(v.batch_id for v in violations))

    # 总违规数
    total = len(violations)

    # 各类型占比
    type_percentages = {
        k: round(v / total * 100, 2) if total > 0 else 0
        for k, v in type_counts.items()
    }

    return {
        'total_violations': total,
        'total_batches_with_violations': batches_with_violations,
        'violation_type_counts': dict(type_counts),
        'violation_type_percentages': type_percentages,
        'severity_distribution': dict(severity_counts),
    }
