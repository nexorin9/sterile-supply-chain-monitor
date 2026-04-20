"""
复用器械再处理时间缺口监控 - Web API服务
使用 Flask 实现 REST API 服务
"""

import os
import json
import time
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List, Any

from flask import Flask, request, jsonify, send_file, Response
from dataclasses import asdict

from .config import load_config, ProcessingConfig
from .data_loader import CSSDDataLoader, SurgeryDataLoader
from .linker import build_chains, get_unlinked_records
from .validator import validate_all_batches, get_violations_by_type, sort_violations_by_severity, ViolationDetail
from .models import ViolationType
from .ledger import (
    create_ledger_entries_from_batches,
    format_ledger_text,
    format_ledger_table,
    save_to_csv,
    save_to_excel,
    save_to_json,
    save_to_html,
)
from .summary import generate_summary_dict, get_violation_trend_series
from .logger import setup_logger, get_logger


app = Flask(__name__)

# 全局存储（生产环境应使用数据库或缓存）
# 格式: {"cssd": path, "surgery": path, "batches": [...], "violations": [...], "config": ...}
_analysis_results: Dict[str, Any] = {}


def json_response(data: Any, status: int = 200) -> Response:
    """返回JSON响应，支持中文"""
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2, default=str),
        status=status,
        mimetype="application/json; charset=utf-8"
    )


def error_response(message: str, status: int = 400) -> Response:
    """返回错误响应"""
    return json_response({"error": message, "timestamp": datetime.now().isoformat()}, status)


@app.route("/api/health", methods=["GET"])
def health():
    """
    健康检查接口

    GET /api/health

    返回:
        {
            "status": "healthy",
            "timestamp": "2024-01-01T12:00:00",
            "version": "1.0.0"
        }
    """
    return json_response({
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "version": "1.0.0"
    })


@app.route("/api/upload", methods=["POST"])
def upload():
    """
    上传CSSD和手术室数据文件（支持多文件批量上传）

    POST /api/upload
    Content-Type: multipart/form-data

    参数:
        cssd_file: CSSD批处理记录文件（CSV或Excel，可上传多个）
        surgery_file: 手术室器械领用记录文件（CSV或Excel，可上传多个）

    返回:
        {
            "success": true,
            "message": "文件上传成功",
            "files": {
                "cssd": ["临时文件路径列表"],
                "surgery": ["临时文件路径列表"]
            },
            "timestamp": "2024-01-01T12:00:00"
        }
    """
    try:
        # 检查是否有文件上传
        if 'cssd_file' not in request.files and 'surgery_file' not in request.files:
            return error_response("请上传至少一个文件（cssd_file 或 surgery_file）")

        # 创建临时目录
        temp_dir = tempfile.mkdtemp(prefix="sterile_chain_")

        # 创建子目录用于分类存放
        cssd_temp_dir = os.path.join(temp_dir, "cssd")
        surgery_temp_dir = os.path.join(temp_dir, "surgery")
        os.makedirs(cssd_temp_dir, exist_ok=True)
        os.makedirs(surgery_temp_dir, exist_ok=True)

        cssd_paths = []
        surgery_paths = []

        # 处理CSSD文件（支持多文件）
        cssd_files = request.files.getlist('cssd_file')
        for idx, cssd_file in enumerate(cssd_files):
            if cssd_file and cssd_file.filename:
                cssd_filename = f"cssd_{idx}_{cssd_file.filename}"
                cssd_path = os.path.join(cssd_temp_dir, cssd_filename)
                cssd_file.save(cssd_path)
                cssd_paths.append(cssd_path)

        # 处理手术室文件（支持多文件）
        surgery_files = request.files.getlist('surgery_file')
        for idx, surgery_file in enumerate(surgery_files):
            if surgery_file and surgery_file.filename:
                surgery_filename = f"surgery_{idx}_{surgery_file.filename}"
                surgery_path = os.path.join(surgery_temp_dir, surgery_filename)
                surgery_file.save(surgery_path)
                surgery_paths.append(surgery_path)

        # 保存文件路径到全局存储（支持多文件）
        _analysis_results["cssd_paths"] = cssd_paths
        _analysis_results["surgery_paths"] = surgery_paths
        # 兼容单文件场景
        _analysis_results["cssd_path"] = cssd_paths[0] if len(cssd_paths) == 1 else cssd_temp_dir
        _analysis_results["surgery_path"] = surgery_paths[0] if len(surgery_paths) == 1 else surgery_temp_dir
        _analysis_results["upload_time"] = datetime.now().isoformat()
        _analysis_results["temp_dir"] = temp_dir

        # 清除之前的分析结果
        _analysis_results.pop("batches", None)
        _analysis_results.pop("violations", None)
        _analysis_results.pop("config", None)
        _analysis_results.pop("ledger_entries", None)

        # 获取列名信息（从第一个文件）
        cssd_columns = None
        surgery_columns = None

        if cssd_paths:
            cssd_loader = CSSDDataLoader()
            cssd_columns = cssd_loader.detect_columns(cssd_paths[0])

        if surgery_paths:
            surgery_loader = SurgeryDataLoader()
            surgery_columns = surgery_loader.detect_columns(surgery_paths[0])

        return json_response({
            "success": True,
            "message": f"文件上传成功（{len(cssd_paths)} 个 CSSD，{len(surgery_paths)} 个手术室）",
            "files": {
                "cssd": cssd_paths,
                "surgery": surgery_paths
            },
            "columns": {
                "cssd": cssd_columns,
                "surgery": surgery_columns
            },
            "timestamp": datetime.now().isoformat()
        })

    except Exception as e:
        return error_response(f"文件上传失败: {str(e)}", 500)


@app.route("/api/analyze", methods=["POST"])
def analyze():
    """
    执行数据分析

    POST /api/analyze
    Content-Type: application/json（可选，用于指定配置）

    参数（可选）:
        config_path: 配置文件路径

    返回:
        {
            "success": true,
            "message": "分析完成",
            "summary": {
                "total_batches": 100,
                "violating_batches": 20,
                "compliance_rate": 0.8,
                "total_violations": 35
            },
            "timestamp": "2024-01-01T12:00:00"
        }
    """
    try:
        # 检查是否已上传文件
        cssd_path = _analysis_results.get("cssd_path")
        surgery_path = _analysis_results.get("surgery_path")

        if not cssd_path and not surgery_path:
            return error_response("请先上传文件，使用 POST /api/upload")

        if not cssd_path or not surgery_path:
            return error_response("缺少必要的文件，请同时上传CSSD和手术室文件")

        # 获取配置路径（可选）
        config_path = None
        if request.is_json:
            data = request.get_json()
            config_path = data.get("config_path")

        # 加载配置
        config = load_config(config_path)

        # 加载CSSD数据（支持单文件或目录批量加载）
        cssd_loader = CSSDDataLoader()
        if os.path.isdir(cssd_path):
            cssd_records = cssd_loader.load_from_dir(cssd_path)
        else:
            if not os.path.exists(cssd_path):
                return error_response(f"CSSD文件不存在: {cssd_path}", 404)
            cssd_suffix = Path(cssd_path).suffix.lower()
            if cssd_suffix == '.csv':
                cssd_records = cssd_loader.load_from_csv(cssd_path)
            else:
                cssd_records = cssd_loader.load_from_excel(cssd_path)

        # 加载手术室数据（支持单文件或目录批量加载）
        surgery_loader = SurgeryDataLoader()
        if os.path.isdir(surgery_path):
            surgery_records = surgery_loader.load_from_dir(surgery_path)
        else:
            if not os.path.exists(surgery_path):
                return error_response(f"手术室文件不存在: {surgery_path}", 404)
            surgery_suffix = Path(surgery_path).suffix.lower()
            if surgery_suffix == '.csv':
                surgery_records = surgery_loader.load_from_csv(surgery_path)
            else:
                surgery_records = surgery_loader.load_from_excel(surgery_path)

        # 关联记录
        logger = get_logger()
        logger.info(f"[web/analyze] 开始分析: cssd_path={cssd_path}, surgery_path={surgery_path}")

        start_time = time.time()
        batches = build_chains(cssd_records, surgery_records)

        # 验证违规
        violations = validate_all_batches(batches, config)

        # 创建Ledger条目
        ledger_entries = create_ledger_entries_from_batches(batches, [v.to_dict() for v in violations])

        # 保存结果
        _analysis_results["batches"] = batches
        _analysis_results["violations"] = violations
        _analysis_results["config"] = config
        _analysis_results["ledger_entries"] = ledger_entries
        _analysis_results["analyze_time"] = datetime.now().isoformat()

        # 计算汇总
        violating_batch_ids = len(set(v.batch_id for v in violations))
        compliance_rate = (len(batches) - violating_batch_ids) / len(batches) if len(batches) > 0 else 0

        duration = time.time() - start_time
        logger.info(f"[web/analyze] 分析完成: 批次={len(batches)}, 违规={len(violations)}, 耗时={duration:.2f}秒")

        return json_response({
            "success": True,
            "message": "分析完成",
            "summary": {
                "total_batches": len(batches),
                "violating_batches": violating_batch_ids,
                "compliance_rate": round(compliance_rate, 4),
                "total_violations": len(violations)
            },
            "timestamp": datetime.now().isoformat()
        })

    except FileNotFoundError as e:
        return error_response(f"文件未找到: {str(e)}", 404)
    except Exception as e:
        return error_response(f"分析失败: {str(e)}", 500)


@app.route("/api/ledger", methods=["GET"])
def get_ledger():
    """
    获取违规Ledger列表

    GET /api/ledger?violation_type=TOTAL_TIME_SHORT

    参数:
        violation_type: 可选，按违规类型过滤（如 TOTAL_TIME_SHORT）

    返回:
        {
            "success": true,
            "count": 10,
            "ledger": [
                {
                    "batch_id": "批001",
                    "violation_type": "TOTAL_TIME_SHORT",
                    "description": "...",
                    "actual_value": 180,
                    "threshold": 240,
                    "unit": "分钟",
                    "severity": 5,
                    "link": "总处理",
                    "patient_id": "患者001",
                    "surgery_room": "手术间1",
                    "detected_time": "2024-01-01T12:00:00"
                },
                ...
            ],
            "timestamp": "2024-01-01T12:00:00"
        }
    """
    try:
        ledger_entries = _analysis_results.get("ledger_entries")

        if ledger_entries is None:
            return error_response("请先执行分析，使用 POST /api/analyze", 400)

        # 按违规类型过滤
        violation_type = request.args.get("violation_type")
        if violation_type:
            try:
                vtype = ViolationType[violation_type]
                ledger_entries = [
                    entry for entry in ledger_entries
                    if entry.violation_type == vtype.value
                ]
            except KeyError:
                valid_types = [v.value for v in ViolationType]
                return error_response(f"无效的违规类型 '{violation_type}'，可用类型: {valid_types}")

        # 按严重程度排序
        ledger_entries = sorted(ledger_entries, key=lambda x: x.severity, reverse=True)

        # 转换为字典格式
        ledger_dicts = [asdict(entry) for entry in ledger_entries]

        return json_response({
            "success": True,
            "count": len(ledger_dicts),
            "ledger": ledger_dicts,
            "timestamp": datetime.now().isoformat()
        })

    except Exception as e:
        return error_response(f"获取Ledger失败: {str(e)}", 500)


@app.route("/api/summary", methods=["GET"])
def get_summary():
    """
    获取统计摘要

    GET /api/summary?period=month

    参数:
        period: 可选，趋势统计周期（month或week），默认month

    返回:
        {
            "success": true,
            "summary": {
                "generated_at": "2024-01-01T12:00:00",
                "period_type": "month",
                "overall": {...},
                "by_department": [...],
                "by_batch_type": [...],
                "trend": [...]
            }
        }
    """
    try:
        batches = _analysis_results.get("batches")
        config = _analysis_results.get("config")

        if batches is None or config is None:
            return error_response("请先执行分析，使用 POST /api/analyze", 400)

        period = request.args.get("period", "month")
        if period not in ["month", "week"]:
            period = "month"

        summary = generate_summary_dict(batches, config, period)

        return json_response({
            "success": True,
            "summary": summary
        })

    except Exception as e:
        return error_response(f"获取摘要失败: {str(e)}", 500)


@app.route("/api/trend", methods=["GET"])
def get_trend():
    """
    获取违规趋势数据（用于ECharts绑制折线图）

    GET /api/trend?period=month

    参数:
        period: 可选，统计周期（month或week），默认month

    返回:
        {
            "success": true,
            "trend": {
                "xAxis_data": ["2024-01", "2024-02", ...],
                "series_data": [
                    {"name": "总处理时间不足", "type": "line", "data": [5, 3, ...]},
                    ...
                ],
                "violation_types": ["TOTAL_TIME_SHORT", ...]
            }
        }
    """
    try:
        batches = _analysis_results.get("batches")
        config = _analysis_results.get("config")

        if batches is None or config is None:
            return error_response("请先执行分析，使用 POST /api/analyze", 400)

        period = request.args.get("period", "month")
        if period not in ["month", "week"]:
            period = "month"

        trend = get_violation_trend_series(batches, config, period)

        return json_response({
            "success": True,
            "trend": trend
        })

    except Exception as e:
        return error_response(f"获取趋势数据失败: {str(e)}", 500)


@app.route("/api/export", methods=["POST"])
def export_ledger():
    """
    导出Ledger到指定格式

    POST /api/export
    Content-Type: application/json

    参数:
        format: 导出格式（csv、excel、html、json）
        violation_type: 可选，按违规类型过滤

    返回:
        文件下载响应
    """
    try:
        ledger_entries = _analysis_results.get("ledger_entries")

        if ledger_entries is None:
            return error_response("请先执行分析，使用 POST /api/analyze", 400)

        if not request.is_json:
            return error_response("请求body必须是JSON格式")

        data = request.get_json()
        export_format = data.get("format", "csv").lower()

        if export_format not in ["csv", "excel", "html", "json"]:
            return error_response(f"无效的导出格式 '{export_format}'，可用格式: csv, excel, html, json")

        # 按违规类型过滤（可选）
        violation_type = data.get("violation_type")
        if violation_type:
            try:
                vtype = ViolationType[violation_type]
                ledger_entries = [
                    entry for entry in ledger_entries
                    if entry.violation_type == vtype.value
                ]
            except KeyError:
                return error_response(f"无效的违规类型 '{violation_type}'")

        # 创建临时文件
        temp_dir = _analysis_results.get("temp_dir") or tempfile.mkdtemp()
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")

        if export_format == "csv":
            file_path = os.path.join(temp_dir, f"ledger_{timestamp}.csv")
            save_to_csv(ledger_entries, file_path)
            return send_file(file_path, mimetype="text/csv", as_attachment=True,
                           download_name=f"violations_{timestamp}.csv")

        elif export_format == "excel":
            file_path = os.path.join(temp_dir, f"ledger_{timestamp}.xlsx")
            save_to_excel(ledger_entries, file_path)
            return send_file(file_path, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           as_attachment=True, download_name=f"violations_{timestamp}.xlsx")

        elif export_format == "html":
            file_path = os.path.join(temp_dir, f"ledger_{timestamp}.html")
            save_to_html(ledger_entries, file_path)
            return send_file(file_path, mimetype="text/html", as_attachment=True,
                           download_name=f"violations_{timestamp}.html")

        elif export_format == "json":
            file_path = os.path.join(temp_dir, f"ledger_{timestamp}.json")
            save_to_json(ledger_entries, file_path)
            return send_file(file_path, mimetype="application/json", as_attachment=True,
                           download_name=f"violations_{timestamp}.json")

    except Exception as e:
        return error_response(f"导出失败: {str(e)}", 500)


@app.route("/api/columns", methods=["GET"])
def get_columns():
    """
    获取已上传文件的列名

    GET /api/columns?file_type=cssd

    参数:
        file_type: 文件类型（cssd或surgery）

    返回:
        {
            "success": true,
            "file_type": "cssd",
            "columns": ["批次号", "回收时间", ...]
        }
    """
    try:
        file_type = request.args.get("file_type", "cssd").lower()

        if file_type not in ["cssd", "surgery"]:
            return error_response("无效的file_type，可用值: cssd, surgery")

        file_path = _analysis_results.get(f"{file_type}_path")

        if not file_path:
            return error_response(f"未找到{file_type}文件，请先上传")

        if file_type == "cssd":
            loader = CSSDDataLoader()
        else:
            loader = SurgeryDataLoader()

        columns = loader.detect_columns(file_path)

        return json_response({
            "success": True,
            "file_type": file_type,
            "columns": columns
        })

    except Exception as e:
        return error_response(f"获取列名失败: {str(e)}", 500)


@app.route("/api/unlinked", methods=["GET"])
def get_unlinked():
    """
    获取未关联的 CSSD 和手术室记录

    GET /api/unlinked

    返回:
        {
            "success": true,
            "unlinked_cssd": [...],
            "unlinked_surgery": [...],
            "stats": {
                "cssd_count": 10,
                "surgery_count": 5
            }
        }
    """
    try:
        batches = _analysis_results.get("batches")
        cssd_path = _analysis_results.get("cssd_path")
        surgery_path = _analysis_results.get("surgery_path")

        if batches is None:
            return error_response("请先执行分析，使用 POST /api/analyze", 400)

        # 加载原始数据以获取未关联记录
        cssd_loader = CSSDDataLoader()
        surgery_loader = SurgeryDataLoader()

        cssd_records = []
        surgery_records = []

        if cssd_path:
            cssd_suffix = Path(cssd_path).suffix.lower()
            if cssd_suffix == '.csv':
                cssd_records = cssd_loader.load_from_csv(cssd_path)
            else:
                cssd_records = cssd_loader.load_from_excel(cssd_path)

        if surgery_path:
            surgery_suffix = Path(surgery_path).suffix.lower()
            if surgery_suffix == '.csv':
                surgery_records = surgery_loader.load_from_csv(surgery_path)
            else:
                surgery_records = surgery_loader.load_from_excel(surgery_path)

        # 获取未关联记录
        unlinked = get_unlinked_records(cssd_records, surgery_records)

        # 转换为字典格式
        def record_to_dict(r):
            return {
                'batch_id': r.batch_id,
                'patient_id': r.patient_id if hasattr(r, 'patient_id') else None,
                'surgery_room': r.surgery_room if hasattr(r, 'surgery_room') else None,
                'pickup_time': r.pickup_time.isoformat() if hasattr(r, 'pickup_time') and r.pickup_time else None,
                'return_time': r.return_time.isoformat() if hasattr(r, 'return_time') and r.return_time else None,
                'recovery_time': r.recovery_time.isoformat() if hasattr(r, 'recovery_time') and r.recovery_time else None,
                'issue_time': r.issue_time.isoformat() if hasattr(r, 'issue_time') and r.issue_time else None,
            }

        unlinked_cssd = [record_to_dict(r) for r in unlinked['unlinked_cssd']]
        unlinked_surgery = [record_to_dict(r) for r in unlinked['unlinked_surgery']]

        return json_response({
            "success": True,
            "unlinked_cssd": unlinked_cssd,
            "unlinked_surgery": unlinked_surgery,
            "stats": {
                "cssd_count": len(unlinked_cssd),
                "surgery_count": len(unlinked_surgery)
            }
        })

    except Exception as e:
        return error_response(f"获取未关联记录失败: {str(e)}", 500)


@app.route("/")
def index():
    """
    主页 - 返回前端HTML页面
    """
    from flask import send_from_directory
    import os
    # 获取 web.py 所在目录的父目录（即项目根目录）
    current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    web_dir = os.path.join(current_dir, 'web')
    return send_from_directory(web_dir, 'index.html')


def run_server(host: str = "0.0.0.0", port: int = 5000, debug: bool = False):
    """
    启动Flask服务器

    Args:
        host: 服务器地址
        port: 端口号
        debug: 是否开启调试模式
    """
    # 初始化日志系统
    setup_logger(name="sterile_supply_chain", verbose=debug)
    logger = get_logger()
    logger.info(f"[web] Web服务启动: host={host}, port={port}, debug={debug}")

    # 尝试处理端口占用
    import socket
    while True:
        try:
            app.run(host=host, port=port, debug=debug)
            break
        except OSError:
            if port < 65535:
                logger.warning(f"端口 {port} 已被占用，自动切换到 {port + 1}")
                port += 1
            else:
                raise


if __name__ == "__main__":
    run_server()