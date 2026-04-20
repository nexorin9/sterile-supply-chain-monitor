#!/usr/bin/env python
"""
复用器械再处理时间缺口监控 - CLI入口点

用法：
    python cli_main.py --help
    python cli_main.py analyze --cssd data/cssd.csv --surgery data/surgery.csv
    python cli_main.py report --cssd data/cssd.csv --surgery data/surgery.csv -O report.html
    python cli_main.py summary --cssd data/cssd.csv --surgery data/surgery.csv
"""

import sys
from pathlib import Path

# 添加 src 目录到 Python 路径
src_path = Path(__file__).parent / "src"
sys.path.insert(0, str(src_path))

from sterile_supply_chain.cli import cli


if __name__ == '__main__':
    cli()