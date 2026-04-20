"""
复用器械再处理时间缺口监控 - 配置模块
定义国家规范时间窗口参数（WS 310-2016）
"""

from dataclasses import dataclass, field
from typing import Optional
import yaml
from pathlib import Path


@dataclass
class ProcessingConfig:
    """
    CSSD复用器械处理各环节时间阈值配置
    所有时间单位：分钟
    """
    # 回收后到清洗开始最长等待时间（分钟）
    # WS 310-2016要求：器械回收后应尽快清洗，一般不宜超过2小时
    recovery_to_clean_max: float = 120.0

    # 清洗最小时间（分钟）
    clean_min: float = 10.0

    # 消毒最小时间（分钟）
    disinfect_min: float = 15.0

    # 灭菌最小时间（分钟）
    sterilize_min: float = 30.0

    # 干燥最小时间（分钟）
    dry_min: float = 30.0

    # 发放前最短存放时间（分钟）- 灭菌后冷却存放时间
    storage_before_issue_min: float = 30.0

    # 总处理时间下限（从回收到发放）（分钟）
    # 灭菌全流程（含冷却）一般不少于4小时
    total_process_min: float = 240.0

    # 灭菌温度下限（摄氏度）
    sterilize_temp_min: float = 134.0

    # 灭菌压力下限（MPa）
    sterilize_pressure_min: float = 0.21


def load_config(config_path: Optional[str] = None) -> ProcessingConfig:
    """
    从YAML文件加载配置

    Args:
        config_path: 配置文件路径，如果为None则使用默认配置

    Returns:
        ProcessingConfig对象
    """
    if config_path is None:
        # 尝试从项目根目录加载config.yaml
        config_path = Path(__file__).parent.parent.parent / "config.yaml"

    config_path = Path(config_path)

    if not config_path.exists():
        # 返回默认配置
        return ProcessingConfig()

    with open(config_path, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)

    if data is None:
        return ProcessingConfig()

    return ProcessingConfig(
        recovery_to_clean_max=data.get('recovery_to_clean_max', ProcessingConfig.recovery_to_clean_max),
        clean_min=data.get('clean_min', ProcessingConfig.clean_min),
        disinfect_min=data.get('disinfect_min', ProcessingConfig.disinfect_min),
        sterilize_min=data.get('sterilize_min', ProcessingConfig.sterilize_min),
        dry_min=data.get('dry_min', ProcessingConfig.dry_min),
        storage_before_issue_min=data.get('storage_before_issue_min', ProcessingConfig.storage_before_issue_min),
        total_process_min=data.get('total_process_min', ProcessingConfig.total_process_min),
        sterilize_temp_min=data.get('sterilize_temp_min', ProcessingConfig.sterilize_temp_min),
        sterilize_pressure_min=data.get('sterilize_pressure_min', ProcessingConfig.sterilize_pressure_min),
    )
