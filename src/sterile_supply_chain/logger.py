"""
复用器械再处理时间缺口监控 - 结构化日志模块
记录分析运行时间、数据加载行数、违规检测数量等关键指标
"""

import logging
import sys
from pathlib import Path
from typing import Optional

# 全局日志器实例
_logger: Optional[logging.Logger] = None


def setup_logger(name: str = "sterile_supply_chain",
                 log_dir: Optional[str] = None,
                 level: int = logging.INFO,
                 verbose: bool = False) -> logging.Logger:
    """
    配置并返回日志器

    Args:
        name: 日志器名称
        log_dir: 日志文件目录（如为 None 则只输出到控制台）
        level: 日志级别
        verbose: 是否启用详细输出（DEBUG级别）

    Returns:
        配置好的日志器
    """
    global _logger

    if _logger is not None:
        return _logger

    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG if verbose else level)
    logger.propagate = False

    # 清除现有 handlers
    logger.handlers.clear()

    # 日志格式
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # 控制台 handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG if verbose else level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 文件 handler（如果指定了日志目录）
    if log_dir:
        log_path = Path(log_dir)
        log_path.mkdir(parents=True, exist_ok=True)

        file_handler = logging.FileHandler(
            log_path / "sterile_supply_chain.log",
            encoding='utf-8'
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    _logger = logger
    return logger


def get_logger() -> logging.Logger:
    """
    获取已配置的日志器

    Returns:
        日志器实例（如果未配置则返回根日志器）
    """
    global _logger
    if _logger is None:
        return logging.getLogger("sterile_supply_chain")
    return _logger


def log_data_loading(logger: logging.Logger,
                     file_path: str,
                     record_count: int,
                     module: str = "data_loader") -> None:
    """
    记录数据加载信息

    Args:
        logger: 日志器
        file_path: 文件路径
        record_count: 加载的记录数
        module: 来源模块
    """
    logger.info(f"[{module}] 数据加载完成: 文件={file_path}, 记录数={record_count}")


def log_data_load_error(logger: logging.Logger,
                        file_path: str,
                        error: str,
                        module: str = "data_loader") -> None:
    """
    记录数据加载错误

    Args:
        logger: 日志器
        file_path: 文件路径
        error: 错误信息
        module: 来源模块
    """
    logger.error(f"[{module}] 数据加载失败: 文件={file_path}, 错误={error}")


def log_linking_results(logger: logging.Logger,
                        total_batches: int,
                        linked_count: int,
                        unlinked_cssd: int,
                        unlinked_surgery: int) -> None:
    """
    记录关联结果

    Args:
        logger: 日志器
        total_batches: 总批次数
        linked_count: 成功关联数
        unlinked_cssd: 未关联 CSSD 记录数
        unlinked_surgery: 未关联手术室记录数
    """
    link_rate = (linked_count / total_batches * 100) if total_batches > 0 else 0
    logger.info(
        f"[linker] 关联完成: 总批次={total_batches}, "
        f"成功关联={linked_count} ({link_rate:.1f}%), "
        f"未关联CSSD={unlinked_cssd}, 未关联手术室={unlinked_surgery}"
    )


def log_validation_results(logger: logging.Logger,
                           total_batches: int,
                           violation_batches: int,
                           total_violations: int,
                           violation_by_type: dict) -> None:
    """
    记录违规检测结果

    Args:
        logger: 日志器
        total_batches: 总批次数
        violation_batches: 存在违规的批次数
        total_violations: 违规总条数
        violation_by_type: 各违规类型统计
    """
    violation_rate = (violation_batches / total_batches * 100) if total_batches > 0 else 0
    logger.info(
        f"[validator] 分析完成: 总批次={total_batches}, "
        f"违规批次={violation_batches} ({violation_rate:.1f}%), "
        f"违规条目={total_violations}"
    )
    if violation_by_type:
        type_str = ", ".join(f"{k}={v}" for k, v in violation_by_type.items())
        logger.debug(f"[validator] 违规类型分布: {type_str}")


def log_analysis_start(logger: logging.Logger,
                      cssd_count: int,
                      surgery_count: int) -> None:
    """
    记录分析开始

    Args:
        logger: 日志器
        cssd_count: CSSD 记录数
        surgery_count: 手术室记录数
    """
    logger.info(
        f"[analyze] 分析开始: CSSD记录={cssd_count}, 手术室记录={surgery_count}"
    )


def log_analysis_complete(logger: logging.Logger,
                          duration_seconds: float,
                          output_path: Optional[str] = None) -> None:
    """
    记录分析完成

    Args:
        logger: 日志器
        duration_seconds: 耗时（秒）
        output_path: 输出文件路径（如有）
    """
    msg = f"[analyze] 分析完成: 耗时={duration_seconds:.2f}秒"
    if output_path:
        msg += f", 输出={output_path}"
    logger.info(msg)


def log_export(logger: logging.Logger,
               format: str,
               file_path: str,
               record_count: int) -> None:
    """
    记录导出操作

    Args:
        logger: 日志器
        format: 导出格式（csv/excel/html/json）
        file_path: 输出文件路径
        record_count: 导出记录数
    """
    logger.info(
        f"[export] 导出完成: 格式={format}, 文件={file_path}, 记录数={record_count}"
    )