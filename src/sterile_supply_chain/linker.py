"""
复用器械再处理时间缺口监控 - 数据关联引擎
以 batch_id 为主键关联 CSSD 批处理记录与手术室器械领用记录
构建「使用→CSSD处理→再次使用」时间链
"""

import logging
from typing import List, Dict, Tuple, Optional
from collections import defaultdict

from .models import CSSDRecord, SurgeryRecord, ProcessedBatch
from .time_utils import calculate_duration_minutes, calculate_interval_hours, calculate_total_processing_time

# 获取日志器
logger = logging.getLogger("sterile_supply_chain")


def link_records(cssd_records: List[CSSDRecord],
                 surgery_records: List[SurgeryRecord]) -> List[ProcessedBatch]:
    """
    以 batch_id 为主键关联 CSSD 记录和手术室记录

    关联逻辑：
    1. 同一批次号的器械包：患者A使用后归还 → CSSD处理 → 患者B领用
    2. CSSD 记录的 issue_time 应在 previous_surgery.return_time 之后
    3. CSSD 记录的 recovery_time 应在 current_surgery.pickup_time 之前（逻辑上）

    Args:
        cssd_records: CSSD 批处理记录列表
        surgery_records: 手术室领用记录列表

    Returns:
        关联后的 ProcessedBatch 列表
    """
    # 按 batch_id 分组
    cssd_by_batch: Dict[str, List[CSSDRecord]] = defaultdict(list)
    surgery_by_batch: Dict[str, List[SurgeryRecord]] = defaultdict(list)

    for cssd in cssd_records:
        if cssd.batch_id:
            cssd_by_batch[cssd.batch_id].append(cssd)

    for surgery in surgery_records:
        if surgery.batch_id:
            surgery_by_batch[surgery.batch_id].append(surgery)

    # 构建关联批次
    batches: List[ProcessedBatch] = []

    # 处理每个批次号
    for batch_id in cssd_by_batch.keys():
        cssd_list = cssd_by_batch[batch_id]
        surgery_list = surgery_by_batch.get(batch_id, [])

        if not surgery_list:
            # 有 CSSD 记录但无手术室记录 - 视为未匹配 CSSD
            for cssd in cssd_list:
                batch = ProcessedBatch(
                    batch_id=batch_id,
                    cssd_record=cssd,
                    previous_surgery=None,
                    current_surgery=None,
                )
                _calculate_batch_metrics(batch)
                batches.append(batch)
            continue

        # 为每个 CSSD 记录尝试关联手术室记录
        for cssd in cssd_list:
            # 排序手术室记录（按归还时间）
            sorted_surgeries = sorted(
                [s for s in surgery_list if s.return_time is not None],
                key=lambda s: s.return_time
            )

            if not sorted_surgeries:
                # 无有效的归还记录
                batch = ProcessedBatch(
                    batch_id=batch_id,
                    cssd_record=cssd,
                    previous_surgery=None,
                    current_surgery=None,
                )
                _calculate_batch_metrics(batch)
                batches.append(batch)
                continue

            # 找到前一次使用（归还时间 < CSSD 发放时间 的最近记录）
            previous_surgery = None
            current_surgery = None

            if cssd.issue_time is not None:
                # 找前一次：归还时间 < 发放时间
                for surgery in reversed(sorted_surgeries):
                    if surgery.return_time and surgery.return_time < cssd.issue_time:
                        previous_surgery = surgery
                        break

                # 找本次：领用时间 >= 发放时间
                for surgery in sorted_surgeries:
                    if surgery.pickup_time and surgery.pickup_time >= cssd.issue_time:
                        current_surgery = surgery
                        break
            else:
                # 没有发放时间，尝试找最近的
                if sorted_surgeries:
                    current_surgery = sorted_surgeries[-1]

            batch = ProcessedBatch(
                batch_id=batch_id,
                cssd_record=cssd,
                previous_surgery=previous_surgery,
                current_surgery=current_surgery,
            )
            _calculate_batch_metrics(batch)
            batches.append(batch)

    return batches


def build_chains(cssd_records: List[CSSDRecord],
                 surgery_records: List[SurgeryRecord]) -> List[ProcessedBatch]:
    """
    为每个器械包建立「使用→CSSD处理→再次使用」时间链

    处理逻辑：
    1. 按 batch_id 分组
    2. 对每个批次内的记录按时间排序
    3. 构建相邻记录之间的关联关系
    4. 处理同一器械包一天内多次使用的情况
    5. 处理器械包在CSSD中停留超过24小时的情况（积压待处理批次）
    6. 处理手术室归还时间早于CSSD发放时间的逻辑错误

    Args:
        cssd_records: CSSD 批处理记录列表
        surgery_records: 手术室领用记录列表

    Returns:
        按时间排序的 ProcessedBatch 列表
    """
    # 首先进行基础关联
    batches = link_records(cssd_records, surgery_records)

    # 按 batch_id 和时间排序
    batches.sort(key=lambda b: (
        b.batch_id,
        b.cssd_record.issue_time if b.cssd_record.issue_time else b.cssd_record.recovery_time
    ))

    # 计算关联统计
    linked_count = sum(1 for b in batches if b.previous_surgery or b.current_surgery)
    unlinked_cssd_count = sum(1 for b in batches if b.previous_surgery is None and b.current_surgery is None)
    logger.info(
        f"[linker] 关联完成: 总批次={len(batches)}, "
        f"成功关联={linked_count}, "
        f"未关联CSSD={unlinked_cssd_count}"
    )

    return batches


def _calculate_batch_metrics(batch: ProcessedBatch) -> None:
    """
    计算批次的相关时长指标

    Args:
        batch: ProcessedBatch 对象（就地修改）
    """
    record = batch.cssd_record

    # 计算 CSSD 各环节时长
    if record.recovery_time and record.clean_start_time:
        batch.recovery_to_clean_interval = calculate_duration_minutes(
            record.recovery_time, record.clean_start_time
        )

    if record.clean_start_time and record.clean_end_time:
        batch.clean_duration = calculate_duration_minutes(
            record.clean_start_time, record.clean_end_time
        )

    if record.disinfect_start_time and record.disinfect_end_time:
        batch.disinfect_duration = calculate_duration_minutes(
            record.disinfect_start_time, record.disinfect_end_time
        )

    if record.dry_start_time and record.dry_end_time:
        batch.dry_duration = calculate_duration_minutes(
            record.dry_start_time, record.dry_end_time
        )

    if record.sterilize_start_time and record.sterilize_end_time:
        batch.sterilize_duration = calculate_duration_minutes(
            record.sterilize_start_time, record.sterilize_end_time
        )

    # 计算 CSSD 总处理时长
    batch.total_processing_time = calculate_total_processing_time(record)

    # 计算患者使用间隔
    if batch.previous_surgery and batch.previous_surgery.return_time:
        if batch.current_surgery and batch.current_surgery.pickup_time:
            batch.patient_interval_hours = calculate_interval_hours(
                batch.previous_surgery.return_time,
                batch.current_surgery.pickup_time
            )
        elif record.issue_time:
            # 使用 CSSD 发放时间作为下次使用起点
            batch.patient_interval_hours = calculate_interval_hours(
                batch.previous_surgery.return_time,
                record.issue_time
            )


def unlinked_surgery_records(cssd_records: List[CSSDRecord],
                              surgery_records: List[SurgeryRecord]) -> List[SurgeryRecord]:
    """
    获取无法关联到 CSSD 记录的手术领用记录

    可能是外院器械、紧急处理或数据缺失

    Args:
        cssd_records: CSSD 批处理记录列表
        surgery_records: 手术室领用记录列表

    Returns:
        无法关联的手术记录列表
    """
    # 收集所有已关联的批次号
    linked_batch_ids = set()
    for cssd in cssd_records:
        if cssd.batch_id:
            linked_batch_ids.add(cssd.batch_id)

    # 筛选无法关联的记录
    unlinked = []
    for surgery in surgery_records:
        if surgery.batch_id and surgery.batch_id not in linked_batch_ids:
            unlinked.append(surgery)

    return unlinked


def unlinked_cssd_records(cssd_records: List[CSSDRecord],
                          surgery_records: List[SurgeryRecord]) -> List[CSSDRecord]:
    """
    获取无法关联到手术室记录的 CSSD 处理批次

    可能是积压待处理、数据未录入或外院器械

    Args:
        cssd_records: CSSD 批处理记录列表
        surgery_records: 手术室领用记录列表

    Returns:
        无法关联的 CSSD 记录列表
    """
    # 收集所有已关联的批次号（手术室有记录的）
    linked_batch_ids = set()
    for surgery in surgery_records:
        if surgery.batch_id:
            linked_batch_ids.add(surgery.batch_id)

    # 筛选无法关联的记录（有手术室数据但批次号不在 CSSD 中的）
    # 注意：这里我们保留所有 CSSD 记录，因为 CSSD 处理是独立的
    # 只有当手术室有对应记录但 CSSD 没有时，才算未关联
    unlinked = []
    for cssd in cssd_records:
        if cssd.batch_id and cssd.batch_id not in linked_batch_ids:
            unlinked.append(cssd)

    return unlinked


def get_batch_ids_with_sterilization_issues(batches: List[ProcessedBatch]) -> List[str]:
    """
    获取灭菌温度或压力不达标的批次号列表

    Args:
        batches: ProcessedBatch 列表

    Returns:
      存在灭菌问题的批次号列表
    """
    from .models import ViolationType
    issues = []
    for batch in batches:
        if batch.cssd_record.sterilize_temp is not None:
            if batch.cssd_record.sterilize_temp < 134.0:
                issues.append(batch.batch_id)
        if batch.cssd_record.sterilize_pressure is not None:
            if batch.cssd_record.sterilize_pressure < 0.21:
                issues.append(batch.batch_id)
    return issues


def get_delayed_batches(batches: List[ProcessedBatch],
                        threshold_hours: float = 24.0) -> List[ProcessedBatch]:
    """
    获取在 CSSD 中停留超过阈值的批次（可能是积压待处理）

    Args:
        batches: ProcessedBatch 列表
        threshold_hours: 超时阈值（小时），默认24小时

    Returns:
        超时批次列表
    """
    delayed = []
    for batch in batches:
        if batch.patient_interval_hours is not None and batch.patient_interval_hours > threshold_hours:
            delayed.append(batch)
    return delayed


def get_reordered_batches(batches: List[ProcessedBatch]) -> List[ProcessedBatch]:
    """
    获取存在时间逻辑错误的批次
    （归还时间早于发放时间等）

    Args:
        batches: ProcessedBatch 列表

    Returns:
        存在逻辑错误的批次列表
    """
    reordered = []
    for batch in batches:
        cssd = batch.cssd_record
        # 检查：归还时间 > 发放时间（逻辑错误）
        if batch.previous_surgery and batch.previous_surgery.return_time and cssd.issue_time:
            if batch.previous_surgery.return_time > cssd.issue_time:
                reordered.append(batch)
                continue
        # 检查：领用时间 < 发放时间（逻辑错误）
        if batch.current_surgery and batch.current_surgery.pickup_time and cssd.issue_time:
            if batch.current_surgery.pickup_time < cssd.issue_time:
                reordered.append(batch)
                continue
    return reordered


def get_unlinked_records(cssd_records: List[CSSDRecord],
                          surgery_records: List[SurgeryRecord]) -> Dict[str, List]:
    """
    获取所有未关联记录

    Args:
        cssd_records: CSSD 批处理记录列表
        surgery_records: 手术室领用记录列表

    Returns:
        包含 unlinked_cssd 和 unlinked_surgery 两个列表的字典
    """
    return {
        'unlinked_cssd': unlinked_cssd_records(cssd_records, surgery_records),
        'unlinked_surgery': unlinked_surgery_records(cssd_records, surgery_records),
    }


def calculate_link_stats(batches: List[ProcessedBatch],
                          total_cssd: int,
                          total_surgery: int) -> Dict[str, any]:
    """
    计算关联统计信息

    Args:
        batches: ProcessedBatch 列表
        total_cssd: CSSD 记录总数
        total_surgery: 手术室记录总数

    Returns:
        统计信息字典
    """
    linked_cssd = sum(1 for b in batches if b.previous_surgery or b.current_surgery)
    linked_surgery = sum(1 for b in batches
                        if b.previous_surgery is not None or b.current_surgery is not None)

    return {
        'total_cssd_records': total_cssd,
        'total_surgery_records': total_surgery,
        'total_processed_batches': len(batches),
        'linked_cssd_count': linked_cssd,
        'linked_surgery_count': linked_surgery,
        'link_rate_cssd': linked_cssd / total_cssd if total_cssd > 0 else 0,
        'link_rate_surgery': linked_surgery / total_surgery if total_surgery > 0 else 0,
    }
