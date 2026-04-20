#!/usr/bin/env python
"""
复用器械再处理时间缺口监控 - CLI 快捷运行脚本

默认使用示例数据运行 analyze 命令，输出违规 Ledger 到标准输出。

用法：
    # 使用默认示例数据
    python run_cli.py

    # 指定自定义数据文件
    python run_cli.py --cssd data/my_cssd.csv --surgery data/my_surgery.csv

    # 生成 HTML 报告
    python run_cli.py report --output data/report.html --format html

    # 统计摘要
    python run_cli.py summary

    # 指定自定义配置文件
    python run_cli.py --config /path/to/config.yaml analyze

常见选项：
    --config    指定 YAML 配置文件路径（默认：同目录下的 config.yaml）
    --verbose   输出详细日志
"""

import sys
from pathlib import Path

# 添加 src 目录到 Python 路径
src_path = Path(__file__).parent / "src"
sys.path.insert(0, str(src_path))

from sterile_supply_chain.cli import cli

# 若未传入子命令，默认使用 analyze + 示例数据
if __name__ == "__main__":
    default_cssd = Path(__file__).parent / "data" / "cssd_sample.csv"
    default_surgery = Path(__file__).parent / "data" / "surgery_sample.csv"

    if len(sys.argv) == 1:
        # 无参数时默认执行 analyze 并使用示例数据
        sys.argv = [
            sys.argv[0],
            "analyze",
            "--cssd", str(default_cssd),
            "--surgery", str(default_surgery),
        ]

    cli()
