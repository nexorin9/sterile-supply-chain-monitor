"""
复用器械再处理时间缺口监控 - 时间戳解析工具
实现时间戳解析和时长计算工具函数
"""

from datetime import datetime, timedelta
from typing import Optional, Union, List
import pandas as pd

from .models import ProcessedBatch, CSSDRecord, ViolationType
from .config import ProcessingConfig


def parse_timestamp(value: Union[str, datetime, float, int, None]) -> Optional[datetime]:
    """
    解析多种日期时间格式

    支持格式：
    - '%Y-%m-%d %H:%M:%S'
    - '%Y/%m/%d %H:%M:%S'
    - '%Y-%m-%d %H:%M'
    - '%Y/%m/%d %H:%M'
    - '%Y-%m-%d'
    - Excel serial date (float/int)

    Args:
        value: 待解析的时间值

    Returns:
        datetime对象，解析失败返回None
    """
    if value is None:
        return None

    if isinstance(value, datetime):
        return value

    if isinstance(value, (float, int)):
        # Excel serial date
        try:
            # Excel日期从1899-12-30开始
            return datetime(1899, 12, 30) + timedelta(days=int(value))
        except (ValueError, OSError):
            return None

    if not isinstance(value, str):
        return None

    value = value.strip()

    # 尝试多种格式
    formats = [
        '%Y-%m-%d %H:%M:%S',
        '%Y/%m/%d %H:%M:%S',
        '%Y-%m-%d %H:%M',
        '%Y/%m/%d %H:%M',
        '%Y-%m-%d',
        '%Y/%m/%d',
    ]

    for fmt in formats:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue

    return None


def calculate_duration_minutes(start: Union[datetime, str, None],
                               end: Union[datetime, str, None]) -> Optional[float]:
    """
    计算两个时间戳之间的时长（分钟数）

    Args:
        start: 开始时间
        end: 结束时间

    Returns:
        分钟数（浮点数），解析失败返回None
    """
    start_dt = parse_timestamp(start) if isinstance(start, str) else start
    end_dt = parse_timestamp(end) if isinstance(end, str) else end

    if start_dt is None or end_dt is None:
        return None

    if end_dt < start_dt:
        # 时间倒置，返回负值（可能数据有问题）
        return None

    delta = end_dt - start_dt
    return delta.total_seconds() / 60.0


def calculate_interval_hours(return_time: Union[datetime, str, None],
                               pickup_time: Union[datetime, str, None]) -> Optional[float]:
    """
    计算「患者A归还到患者B领用」的间隔时长（小时）

    Args:
        return_time: 上一个患者归还时间
        pickup_time: 下一个患者领用时间

    Returns:
        间隔小时数，解析失败返回None
    """
    return_val = parse_timestamp(return_time) if isinstance(return_time, str) else return_time
    pickup_val = parse_timestamp(pickup_time) if isinstance(pickup_time, str) else pickup_time

    if return_val is None or pickup_val is None:
        return None

    if pickup_val < return_val:
        # 逻辑错误：领用时间早于归还时间
        return None

    delta = pickup_val - return_val
    return delta.total_seconds() / 3600.0


def calculate_total_processing_time(cssd_record: CSSDRecord) -> Optional[float]:
    """
    从CSSDRecord计算回收到发放总时长

    Args:
        cssd_record: CSSD批处理记录

    Returns:
        总时长（分钟），计算失败返回None
    """
    if cssd_record.recovery_time is None or cssd_record.issue_time is None:
        return None

    if cssd_record.issue_time < cssd_record.recovery_time:
        return None

    delta = cssd_record.issue_time - cssd_record.recovery_time
    return delta.total_seconds() / 60.0


def check_violations(batch: ProcessedBatch, config: ProcessingConfig) -> List[ViolationType]:
    """
    根据配置检测违规项

    Args:
        batch: 关联后的完整批次记录
        config: 处理配置

    Returns:
        违规类型列表
    """
    violations: List[ViolationType] = []

    if batch.cssd_record is None:
        return violations

    record = batch.cssd_record

    # 1. 回收到清洗等待超时
    if (record.recovery_time is not None and
        record.clean_start_time is not None and
        record.recovery_time is not None):
        interval = calculate_duration_minutes(record.recovery_time, record.clean_start_time)
        if interval is not None and interval > config.recovery_to_clean_max:
            violations.append(ViolationType.RECOVERY_TO_CLEAN_DELAY)

    # 2. 清洗时间不足
    if record.clean_start_time is not None and record.clean_end_time is not None:
        duration = calculate_duration_minutes(record.clean_start_time, record.clean_end_time)
        if duration is not None and duration < config.clean_min:
            violations.append(ViolationType.CLEAN_TIME_SHORT)

    # 3. 消毒时间不足
    if record.disinfect_start_time is not None and record.disinfect_end_time is not None:
        duration = calculate_duration_minutes(record.disinfect_start_time, record.disinfect_end_time)
        if duration is not None and duration < config.disinfect_min:
            violations.append(ViolationType.DISINFECT_TIME_SHORT)

    # 4. 灭菌时间不足
    if record.sterilize_start_time is not None and record.sterilize_end_time is not None:
        duration = calculate_duration_minutes(record.sterilize_start_time, record.sterilize_end_time)
        if duration is not None and duration < config.sterilize_min:
            violations.append(ViolationType.STERILIZE_TIME_SHORT)

    # 5. 干燥时间不足
    if record.dry_start_time is not None and record.dry_end_time is not None:
        duration = calculate_duration_minutes(record.dry_start_time, record.dry_end_time)
        if duration is not None and duration < config.dry_min:
            violations.append(ViolationType.DRY_TIME_SHORT)

    # 6. 总处理时间不足
    if batch.total_processing_time is not None and batch.total_processing_time < config.total_process_min:
        violations.append(ViolationType.TOTAL_TIME_SHORT)

    # 7. 灭菌温度不达标
    if (record.sterilize_temp is not None and
        record.sterilize_temp < config.sterilize_temp_min):
        violations.append(ViolationType.STERILIZE_TEMP_LOW)

    # 8. 灭菌压力不达标
    if (record.sterilize_pressure is not None and
        record.sterilize_pressure < config.sterilize_pressure_min):
        violations.append(ViolationType.STERILIZE_PRESSURE_LOW)

    return violations