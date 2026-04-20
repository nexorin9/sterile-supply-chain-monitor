"""
复用器械再处理时间缺口监控 - 数据模型
定义CSSD批处理记录、手术室领用记录、关联批次记录和违规类型枚举
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional, List


class ViolationType(Enum):
    """违规类型枚举"""
    # 回收到清洗等待超时
    RECOVERY_TO_CLEAN_DELAY = "RECOVERY_TO_CLEAN_DELAY"
    # 清洗时间不足
    CLEAN_TIME_SHORT = "CLEAN_TIME_SHORT"
    # 消毒时间不足
    DISINFECT_TIME_SHORT = "DISINFECT_TIME_SHORT"
    # 灭菌时间不足
    STERILIZE_TIME_SHORT = "STERILIZE_TIME_SHORT"
    # 干燥时间不足
    DRY_TIME_SHORT = "DRY_TIME_SHORT"
    # 总处理时间不足
    TOTAL_TIME_SHORT = "TOTAL_TIME_SHORT"
    # 灭菌温度不达标
    STERILIZE_TEMP_LOW = "STERILIZE_TEMP_LOW"
    # 灭菌压力不达标
    STERILIZE_PRESSURE_LOW = "STERILIZE_PRESSURE_LOW"

    @property
    def description(self) -> str:
        """返回违规类型的中文描述"""
        descriptions = {
            ViolationType.RECOVERY_TO_CLEAN_DELAY: "回收到清洗等待超时",
            ViolationType.CLEAN_TIME_SHORT: "清洗时间不足",
            ViolationType.DISINFECT_TIME_SHORT: "消毒时间不足",
            ViolationType.STERILIZE_TIME_SHORT: "灭菌时间不足",
            ViolationType.DRY_TIME_SHORT: "干燥时间不足",
            ViolationType.TOTAL_TIME_SHORT: "总处理时间不足",
            ViolationType.STERILIZE_TEMP_LOW: "灭菌温度不达标",
            ViolationType.STERILIZE_PRESSURE_LOW: "灭菌压力不达标",
        }
        return descriptions.get(self, str(self.value))

    @property
    def severity(self) -> int:
        """
        返回违规严重程度等级（数字越大越严重）
        用于排序和优先级显示
        """
        severity_map = {
            ViolationType.RECOVERY_TO_CLEAN_DELAY: 2,
            ViolationType.CLEAN_TIME_SHORT: 3,
            ViolationType.DISINFECT_TIME_SHORT: 3,
            ViolationType.STERILIZE_TIME_SHORT: 4,
            ViolationType.DRY_TIME_SHORT: 2,
            ViolationType.TOTAL_TIME_SHORT: 5,  # 总处理时间不足是综合问题，风险最高
            ViolationType.STERILIZE_TEMP_LOW: 6,  # 灭菌失败是最高风险
            ViolationType.STERILIZE_PRESSURE_LOW: 6,
        }
        return severity_map.get(self, 1)


@dataclass
class CSSDRecord:
    """
    消毒供应中心单条批处理记录
    """
    batch_id: str                          # 批次号（主键）
    item_count: int = 0                    # 器械数量

    # 时间戳字段（可选，因为实际数据可能存在空值）
    recovery_time: Optional[datetime] = None     # 回收时间
    classification_time: Optional[datetime] = None  # 分类时间

    # 清洗环节
    clean_start_time: Optional[datetime] = None   # 清洗开始时间
    clean_end_time: Optional[datetime] = None     # 清洗结束时间

    # 消毒环节
    disinfect_start_time: Optional[datetime] = None  # 消毒开始时间
    disinfect_end_time: Optional[datetime] = None    # 消毒结束时间

    # 干燥环节
    dry_start_time: Optional[datetime] = None   # 干燥开始时间
    dry_end_time: Optional[datetime] = None     # 干燥结束时间

    # 包装环节
    packaging_time: Optional[datetime] = None   # 包装时间

    # 灭菌环节
    sterilize_start_time: Optional[datetime] = None  # 灭菌开始时间
    sterilize_end_time: Optional[datetime] = None     # 灭菌结束时间
    sterilize_temp: Optional[float] = None      # 灭菌温度（摄氏度）
    sterilize_pressure: Optional[float] = None  # 灭菌压力（MPa）

    # 发放环节
    issue_time: Optional[datetime] = None      # 发放时间

    # 操作者
    operator: Optional[str] = None             # 操作者姓名


@dataclass
class SurgeryRecord:
    """
    手术室器械领用记录
    """
    batch_id: str                          # 批次号（关联CSSD记录）
    patient_id: str = ""                    # 患者ID/住院号
    surgery_room: Optional[str] = None     # 手术间
    pickup_time: Optional[datetime] = None  # 领用时间
    return_time: Optional[datetime] = None  # 归还时间
    surgery_type: Optional[str] = None      # 手术类型
    surgeon: Optional[str] = None           # 主刀医生


@dataclass
class ProcessedBatch:
    """
    关联后的完整批次记录
    整合CSSDRecord + 前次SurgeryRecord + 本次SurgeryRecord
    包含各环节时间戳和计算字段
    """
    # 核心批次信息
    batch_id: str
    cssd_record: CSSDRecord

    # 前一次使用记录（器械包从上一个患者使用后归还到CSSD）
    previous_surgery: Optional[SurgeryRecord] = None

    # 本次使用记录（器械包经CSSD处理后被下一个患者使用）
    current_surgery: Optional[SurgeryRecord] = None

    # 计算字段（分钟）- 各环节时长
    recovery_to_clean_interval: Optional[float] = None   # 回收到清洗等待时长
    clean_duration: Optional[float] = None                # 清洗时长
    disinfect_duration: Optional[float] = None            # 消毒时长
    dry_duration: Optional[float] = None                  # 干燥时长
    sterilize_duration: Optional[float] = None            # 灭菌时长
    total_processing_time: Optional[float] = None         # CSSD总处理时长（回收到发放）

    # 患者使用间隔（从上一个患者归还到下一个患者领用）
    patient_interval_hours: Optional[float] = None

    # 违规标记
    violations: List[ViolationType] = field(default_factory=list)

    # 元数据
    record_created_at: datetime = field(default_factory=datetime.now)

    def has_violation(self) -> bool:
        """检查是否存在违规"""
        return len(self.violations) > 0

    def get_violation_count(self) -> int:
        """获取违规数量"""
        return len(self.violations)

    def get_highest_severity(self) -> int:
        """获取最高违规严重程度"""
        if not self.violations:
            return 0
        return max(v.severity for v in self.violations)
