"""
复用器械再处理时间缺口监控 - Ledger输出生成器
将违规检测结果转换为中式台账格式，支持多种输出格式
"""

import csv
import json
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import List, Optional, Dict, Any

from .models import ProcessedBatch, ViolationType


@dataclass
class LedgerEntry:
    """
    台账条目
    """
    batch_id: str                          # 批次号
    violation_type: str                     # 违规类型
    violation_description: str              # 违规描述
    actual_value: Optional[float]           # 实际值
    threshold: Optional[float]             # 阈值
    unit: str                              # 单位
    severity: int                          # 严重程度
    violation_link: str                     # 违规环节
    patient_id: Optional[str] = None       # 患者信息（可选）
    surgery_room: Optional[str] = None      # 手术间（可选）
    detected_at: Optional[str] = None      # 发现时间

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            'batch_id': self.batch_id,
            'violation_type': self.violation_type,
            'violation_description': self.violation_description,
            'actual_value': self.actual_value,
            'threshold': self.threshold,
            'unit': self.unit,
            'severity': self.severity,
            'violation_link': self.violation_link,
            'patient_id': self.patient_id,
            'surgery_room': self.surgery_room,
            'detected_at': self.detected_at,
        }


def create_ledger_entry_from_violation(violation_dict: Dict,
                                        batch: Optional[ProcessedBatch] = None) -> LedgerEntry:
    """
    从 ViolationDetail 字典或对象创建 LedgerEntry

    Args:
        violation_dict: 违规明细字典或 ViolationDetail 对象
        batch: 关联的 ProcessedBatch（可选，用于获取患者信息和手术间）

    Returns:
        LedgerEntry 台账条目
    """
    # 提取字段
    if isinstance(violation_dict, dict):
        batch_id = violation_dict.get('batch_id', '')
        violation_type = violation_dict.get('violation_type', '')
        description = violation_dict.get('description', '')
        actual_value = violation_dict.get('actual_value')
        threshold = violation_dict.get('threshold')
        unit = violation_dict.get('unit', '')
        severity = violation_dict.get('severity', 0)
    else:
        # ViolationDetail 对象
        batch_id = violation_dict.batch_id
        violation_type = violation_dict.violation_type.value if hasattr(violation_dict.violation_type, 'value') else str(violation_dict.violation_type)
        description = violation_dict.description
        actual_value = violation_dict.actual_value
        threshold = violation_dict.threshold
        unit = violation_dict.unit
        severity = violation_dict.severity

    # 确定违规环节
    violation_link = _get_violation_link(violation_type)

    # 获取患者信息和手术间
    patient_id = None
    surgery_room = None
    if batch is not None and batch.current_surgery is not None:
        patient_id = batch.current_surgery.patient_id
        surgery_room = batch.current_surgery.surgery_room

    return LedgerEntry(
        batch_id=batch_id,
        violation_type=violation_type,
        violation_description=description,
        actual_value=actual_value,
        threshold=threshold,
        unit=unit,
        severity=severity,
        violation_link=violation_link,
        patient_id=patient_id,
        surgery_room=surgery_room,
        detected_at=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    )


def _get_violation_link(violation_type: str) -> str:
    """
    根据违规类型返回违规环节描述

    Args:
        violation_type: 违规类型值

    Returns:
        违规环节中文描述
    """
    link_map = {
        'RECOVERY_TO_CLEAN_DELAY': '回收→清洗环节',
        'CLEAN_TIME_SHORT': '清洗环节',
        'DISINFECT_TIME_SHORT': '消毒环节',
        'STERILIZE_TIME_SHORT': '灭菌环节',
        'DRY_TIME_SHORT': '干燥环节',
        'TOTAL_TIME_SHORT': '整体流程',
        'STERILIZE_TEMP_LOW': '灭菌环节（温度）',
        'STERILIZE_PRESSURE_LOW': '灭菌环节（压力）',
    }
    return link_map.get(violation_type, '未知环节')


def create_ledger_entries_from_batches(
    batches: List[ProcessedBatch],
    violation_details: List[Dict]
) -> List[LedgerEntry]:
    """
    从批次列表和违规明细创建台账条目列表

    Args:
        batches: ProcessedBatch 列表
        violation_details: 违规明细列表（字典格式）

    Returns:
        LedgerEntry 列表
    """
    # 建立 batch_id -> ProcessedBatch 的映射
    batch_map = {b.batch_id: b for b in batches}

    entries = []
    for v in violation_details:
        batch_id = v.get('batch_id', '') if isinstance(v, dict) else v.batch_id
        batch = batch_map.get(batch_id)
        entry = create_ledger_entry_from_violation(v, batch)
        entries.append(entry)

    return entries


def format_ledger_text(entries: List[LedgerEntry]) -> str:
    """
    将 LedgerEntry 列表格式化为等宽字符台账文本（CLI友好）

    Args:
        entries: LedgerEntry 列表

    Returns:
        格式化后的台账文本
    """
    if not entries:
        return "无违规记录\n"

    # 表头
    header = (
        f"{'批次号':<16} "
        f"{'违规类型':<20} "
        f"{'违规描述':<40} "
        f"{'实际值':<10} "
        f"{'阈值':<10} "
        f"{'单位':<6} "
        f"{'严重程度':<8} "
        f"{'违规环节':<15} "
        f"{'患者ID':<12} "
        f"{'手术间':<8} "
        f"{'发现时间':<20}"
    )

    lines = [header]
    lines.append("-" * len(header))

    for entry in entries:
        line = (
            f"{entry.batch_id:<16} "
            f"{entry.violation_type:<20} "
            f"{entry.violation_description[:40]:<40} "
            f"{str(entry.actual_value) if entry.actual_value is not None else 'N/A':<10} "
            f"{str(entry.threshold) if entry.threshold is not None else 'N/A':<10} "
            f"{entry.unit:<6} "
            f"{entry.severity:<8} "
            f"{entry.violation_link:<15} "
            f"{entry.patient_id if entry.patient_id else 'N/A':<12} "
            f"{entry.surgery_room if entry.surgery_room else 'N/A':<8} "
            f"{entry.detected_at if entry.detected_at else 'N/A':<20}"
        )
        lines.append(line)

    return "\n".join(lines)


def format_ledger_table(entries: List[LedgerEntry]) -> List[Dict]:
    """
    将 LedgerEntry 列表转换为字典列表（方便转换为 pandas DataFrame）

    Args:
        entries: LedgerEntry 列表

    Returns:
        字典列表
    """
    return [asdict(entry) for entry in entries]


def save_to_csv(entries: List[LedgerEntry], filepath: str) -> None:
    """
    导出Ledger到CSV文件

    Args:
        entries: LedgerEntry 列表
        filepath: 输出文件路径
    """
    if not entries:
        # 创建带表头的空文件
        fieldnames = [
            'batch_id', 'violation_type', 'violation_description',
            'actual_value', 'threshold', 'unit', 'severity',
            'violation_link', 'patient_id', 'surgery_room', 'detected_at'
        ]
        with open(filepath, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
        return

    fieldnames = [
        'batch_id', 'violation_type', 'violation_description',
        'actual_value', 'threshold', 'unit', 'severity',
        'violation_link', 'patient_id', 'surgery_room', 'detected_at'
    ]

    with open(filepath, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for entry in entries:
            writer.writerow(asdict(entry))


def save_to_excel(entries: List[LedgerEntry], filepath: str) -> None:
    """
    导出Ledger到Excel文件（含格式修饰）

    Args:
        entries: LedgerEntry 列表
        filepath: 输出文件路径
    """
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        raise ImportError("openpyxl is required for Excel export. Install with: pip install openpyxl")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "违规台账"

    # 定义样式
    header_font = Font(name='微软雅黑', bold=True, color='FFFFFF', size=11)
    header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    cell_alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)

    # 高严重程度填充色（红色系）
    high_severity_fill = PatternFill(start_color='FFC7CE', end_color='FFC7CE', fill_type='solid')
    medium_severity_fill = PatternFill(start_color='FFEB9C', end_color='FFEB9C', fill_type='solid')

    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # 表头
    headers = [
        '批次号', '违规类型', '违规描述', '实际值', '阈值',
        '单位', '严重程度', '违规环节', '患者ID', '手术间', '发现时间'
    ]
    fieldnames = [
        'batch_id', 'violation_type', 'violation_description',
        'actual_value', 'threshold', 'unit', 'severity',
        'violation_link', 'patient_id', 'surgery_room', 'detected_at'
    ]

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = thin_border

    # 设置列宽
    column_widths = {
        'A': 16,  # batch_id
        'B': 22,  # violation_type
        'C': 45,  # violation_description
        'D': 12,  # actual_value
        'E': 12,  # threshold
        'F': 8,   # unit
        'G': 10,  # severity
        'H': 18,  # violation_link
        'I': 14,  # patient_id
        'J': 10,  # surgery_room
        'K': 20,  # detected_at
    }
    for col, width in column_widths.items():
        ws.column_dimensions[col].width = width

    # 数据行
    for row_idx, entry in enumerate(entries, 2):
        row_data = asdict(entry)
        for col_idx, field in enumerate(fieldnames, 1):
            value = row_data.get(field)
            # 处理 None 值
            if value is None:
                value = ''
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.alignment = cell_alignment
            cell.border = thin_border

            # 根据严重程度设置填充色
            severity = entry.severity
            if severity >= 5:  # 高严重程度（5-6）
                cell.fill = high_severity_fill
            elif severity >= 3:  # 中等严重程度（3-4）
                cell.fill = medium_severity_fill

    # 设置行高
    for row in range(2, len(entries) + 2):
        ws.row_dimensions[row].height = 30

    # 添加筛选器
    ws.auto_filter.ref = f"A1:K{len(entries) + 1}"

    wb.save(filepath)


def save_to_json(entries: List[LedgerEntry], filepath: str) -> None:
    """
    导出Ledger到JSON文件（便于系统间对接）

    Args:
        entries: LedgerEntry 列表
        filepath: 输出文件路径
    """
    data = {
        'export_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'total_entries': len(entries),
        'entries': [asdict(entry) for entry in entries]
    }

    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def save_to_html(entries: List[LedgerEntry], filepath: str) -> None:
    """
    生成可打印HTML台账页面

    Args:
        entries: LedgerEntry 列表
        filepath: 输出文件路径
    """
    # 严重程度颜色映射
    severity_colors = {
        6: '#FF0000',  # 红色 - 极高
        5: '#FF6B6B',  # 浅红 - 高
        4: '#FFA500',  # 橙色 - 中高
        3: '#FFD700',  # 金色 - 中
        2: '#90EE90',  # 浅绿 - 低
        1: '#98FB98',  # 淡绿 - 极低
    }

    def get_severity_color(severity: int) -> str:
        return severity_colors.get(severity, '#000000')

    def get_severity_label(severity: int) -> str:
        labels = {
            6: '极高',
            5: '高',
            4: '中高',
            3: '中',
            2: '低',
            1: '极低',
        }
        return labels.get(severity, '未知')

    rows_html = ''
    for entry in entries:
        bg_color = '#FFCCCC' if entry.severity >= 5 else ('#FFFACD' if entry.severity >= 3 else '#E8F5E9')

        rows_html += f'''
        <tr style="background-color: {bg_color};">
            <td>{entry.batch_id}</td>
            <td>{entry.violation_type}</td>
            <td>{entry.violation_description}</td>
            <td>{entry.actual_value if entry.actual_value is not None else 'N/A'}</td>
            <td>{entry.threshold if entry.threshold is not None else 'N/A'}</td>
            <td>{entry.unit}</td>
            <td style="color: {get_severity_color(entry.severity)}; font-weight: bold;">
                {entry.severity} ({get_severity_label(entry.severity)})
            </td>
            <td>{entry.violation_link}</td>
            <td>{entry.patient_id if entry.patient_id else 'N/A'}</td>
            <td>{entry.surgery_room if entry.surgery_room else 'N/A'}</td>
            <td>{entry.detected_at if entry.detected_at else 'N/A'}</td>
        </tr>
        '''

    html_content = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>复用器械再处理违规台账</title>
    <style>
        body {{
            font-family: 'Microsoft YaHei', '微软雅黑', Arial, sans-serif;
            margin: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            background-color: white;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        h1 {{
            text-align: center;
            color: #333;
            margin-bottom: 20px;
        }}
        .summary {{
            margin-bottom: 20px;
            padding: 15px;
            background-color: #f0f7ff;
            border-radius: 5px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 20px;
        }}
        th, td {{
            border: 1px solid #ddd;
            padding: 12px 8px;
            text-align: left;
            font-size: 13px;
        }}
        th {{
            background-color: #4472C4;
            color: white;
            font-weight: bold;
            position: sticky;
            top: 0;
        }}
        tr:nth-child(even) {{
            background-color: #f9f9f9;
        }}
        .print-btn {{
            display: block;
            width: 200px;
            margin: 20px auto;
            padding: 10px 20px;
            background-color: #4472C4;
            color: white;
            border: none;
            border-radius: 5px;
            font-size: 16px;
            cursor: pointer;
        }}
        .print-btn:hover {{
            background-color: #365f9e;
        }}
        @media print {{
            body {{
                background-color: white;
            }}
            .container {{
                box-shadow: none;
            }}
            .print-btn {{
                display: none;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>复用器械再处理违规台账</h1>
        <div class="summary">
            <strong>导出时间：</strong>{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}<br>
            <strong>违规记录总数：</strong>{len(entries)} 条
        </div>
        <button class="print-btn" onclick="window.print()">打印台账</button>
        <table>
            <thead>
                <tr>
                    <th>批次号</th>
                    <th>违规类型</th>
                    <th>违规描述</th>
                    <th>实际值</th>
                    <th>阈值</th>
                    <th>单位</th>
                    <th>严重程度</th>
                    <th>违规环节</th>
                    <th>患者ID</th>
                    <th>手术间</th>
                    <th>发现时间</th>
                </tr>
            </thead>
            <tbody>
                {rows_html if entries else '<tr><td colspan="11" style="text-align: center;">无违规记录</td></tr>'}
            </tbody>
        </table>
    </div>
</body>
</html>
'''

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(html_content)