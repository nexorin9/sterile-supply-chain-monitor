#!/usr/bin/env python
"""
复用器械再处理时间缺口监控 - Web 服务快捷启动脚本

启动 Flask REST API 服务，并自动处理端口占用问题：
若 5000 端口被占用，依次尝试 5001、5002 …，直到找到可用端口。

用法：
    python run_web.py               # 默认监听 0.0.0.0:5000
    python run_web.py --port 8080   # 指定端口
    python run_web.py --debug       # 开启 Flask 调试模式

访问方式：
    浏览器打开 http://localhost:5000  即可使用 Web 界面
    API 文档端点：http://localhost:5000/api/health

指定配置文件：
    在同目录下放置 config.yaml，或通过 STERILE_CONFIG 环境变量指定路径：
        STERILE_CONFIG=/path/to/config.yaml python run_web.py
"""

import sys
import socket
import argparse
from pathlib import Path

# 添加 src 目录到 Python 路径
src_path = Path(__file__).parent / "src"
sys.path.insert(0, str(src_path))


def is_port_available(host: str, port: int) -> bool:
    """检测端口是否可用"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def find_available_port(host: str, start_port: int, max_attempts: int = 10) -> int:
    """从 start_port 开始查找可用端口，最多尝试 max_attempts 次"""
    for port in range(start_port, start_port + max_attempts):
        if is_port_available(host, port):
            return port
        print(f"端口 {port} 已被占用，尝试下一个…")
    raise RuntimeError(f"无法在 {start_port}–{start_port + max_attempts - 1} 范围内找到可用端口")


def main():
    parser = argparse.ArgumentParser(
        description="消毒供应链监控 Web 服务",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="监听地址（默认：0.0.0.0，对外可访问）",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=5000,
        help="监听端口，若被占用自动递增（默认：5000）",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="开启 Flask 调试模式（仅限开发环境，不要用于生产）",
    )
    args = parser.parse_args()

    # 查找可用端口
    available_port = find_available_port(args.host, args.port)
    if available_port != args.port:
        print(f"✔ 自动切换到端口 {available_port}")

    from sterile_supply_chain.web import run_server

    print(f"启动消毒供应链监控 Web 服务：http://{args.host}:{available_port}")
    print("  Web 界面：    http://localhost:{0}".format(available_port))
    print("  API 健康检查：http://localhost:{0}/api/health".format(available_port))
    print("  按 Ctrl+C 停止服务")
    run_server(host=args.host, port=available_port, debug=args.debug)


if __name__ == "__main__":
    main()
