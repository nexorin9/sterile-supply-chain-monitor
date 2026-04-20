"""
复用器械再处理时间缺口监控 - 数据加载模块
从 CSV/Excel 读取 CSSD 批处理记录和手术室领用记录
支持字段名自动映射（兼容不同厂商系统的列名差异）
"""

import csv
import logging
from pathlib import Path
from typing import List, Optional, Dict, Any

import pandas as pd

from .models import CSSDRecord, SurgeryRecord
from .time_utils import parse_timestamp

# 获取日志器
logger = logging.getLogger("sterile_supply_chain")


# CSSD 字段名映射（别名 -> 标准字段名）
CSSD_FIELD_ALIASES: Dict[str, str] = {
    # 批次号
    '批次号': 'batch_id',
    '批号': 'batch_id',
    '包号': 'batch_id',
    '灭菌批号': 'batch_id',
    'batch_id': 'batch_id',
    'BatchID': 'batch_id',
    'batch': 'batch_id',
    'batchid': 'batch_id',
    # 器械数量
    '器械数量': 'item_count',
    'item_count': 'item_count',
    '数量': 'item_count',
    'Count': 'item_count',
    # 回收时间
    '回收时间': 'recovery_time',
    '回收日期': 'recovery_time',
    '回收时间戳': 'recovery_time',
    '回笼时间': 'recovery_time',
    'recovery_time': 'recovery_time',
    'RecoveryTime': 'recovery_time',
    '回收': 'recovery_time',
    # 分类时间
    '分类时间': 'classification_time',
    'classification_time': 'classification_time',
    '分类': 'classification_time',
    # 清洗开始时间
    '清洗开始时间': 'clean_start_time',
    '清洗开始': 'clean_start_time',
    'clean_start_time': 'clean_start_time',
    'CleanStart': 'clean_start_time',
    # 清洗结束时间
    '清洗结束时间': 'clean_end_time',
    '清洗结束': 'clean_end_time',
    'clean_end_time': 'clean_end_time',
    'CleanEnd': 'clean_end_time',
    # 消毒开始时间
    '消毒开始时间': 'disinfect_start_time',
    '消毒开始': 'disinfect_start_time',
    'disinfect_start_time': 'disinfect_start_time',
    'DisinfectStart': 'disinfect_start_time',
    # 消毒结束时间
    '消毒结束时间': 'disinfect_end_time',
    '消毒结束': 'disinfect_end_time',
    'disinfect_end_time': 'disinfect_end_time',
    'DisinfectEnd': 'disinfect_end_time',
    # 干燥开始时间
    '干燥开始时间': 'dry_start_time',
    '干燥开始': 'dry_start_time',
    'dry_start_time': 'dry_start_time',
    'DryStart': 'dry_start_time',
    # 干燥结束时间
    '干燥结束时间': 'dry_end_time',
    '干燥结束': 'dry_end_time',
    'dry_end_time': 'dry_end_time',
    'DryEnd': 'dry_end_time',
    # 包装时间
    '包装时间': 'packaging_time',
    '包装': 'packaging_time',
    'packaging_time': 'packaging_time',
    'PackagingTime': 'packaging_time',
    # 灭菌开始时间
    '灭菌开始时间': 'sterilize_start_time',
    '灭菌开始': 'sterilize_start_time',
    'sterilize_start_time': 'sterilize_start_time',
    'SterilizeStart': 'sterilize_start_time',
    # 灭菌结束时间
    '灭菌结束时间': 'sterilize_end_time',
    '灭菌结束': 'sterilize_end_time',
    'sterilize_end_time': 'sterilize_end_time',
    'SterilizeEnd': 'sterilize_end_time',
    # 灭菌温度
    '灭菌温度': 'sterilize_temp',
    '温度': 'sterilize_temp',
    'sterilize_temp': 'sterilize_temp',
    'Temp': 'sterilize_temp',
    # 灭菌压力
    '灭菌压力': 'sterilize_pressure',
    '压力': 'sterilize_pressure',
    'sterilize_pressure': 'sterilize_pressure',
    'Pressure': 'sterilize_pressure',
    # 发放时间
    '发放时间': 'issue_time',
    '发放日期': 'issue_time',
    '发放时间戳': 'issue_time',
    'issue_time': 'issue_time',
    'IssueTime': 'issue_time',
    '发放': 'issue_time',
    # 操作者
    '操作者': 'operator',
    'operator': 'operator',
    'Operator': 'operator',
    '操作人': 'operator',
    '处理人': 'operator',
}

# 手术室字段名映射
SURGERY_FIELD_ALIASES: Dict[str, str] = {
    # 批次号
    '批次号': 'batch_id',
    '包号': 'batch_id',
    '灭菌批号': 'batch_id',
    '器械包号': 'batch_id',
    'batch_id': 'batch_id',
    'BatchID': 'batch_id',
    'batch': 'batch_id',
    'batchid': 'batch_id',
    # 患者ID
    '患者ID': 'patient_id',
    '住院号': 'patient_id',
    '门诊号': 'patient_id',
    'patient_id': 'patient_id',
    'PatientID': 'patient_id',
    'patient': 'patient_id',
    # 手术间
    '手术间': 'surgery_room',
    '手术室': 'surgery_room',
    'room': 'surgery_room',
    'surgery_room': 'surgery_room',
    '手术间号': 'surgery_room',
    # 领用时间
    '领用时间': 'pickup_time',
    '领用时间戳': 'pickup_time',
    '领取时间': 'pickup_time',
    'pickup_time': 'pickup_time',
    'PickupTime': 'pickup_time',
    '领用': 'pickup_time',
    # 归还时间
    '归还时间': 'return_time',
    '归还时间戳': 'return_time',
    '归还日期': 'return_time',
    'return_time': 'return_time',
    'ReturnTime': 'return_time',
    '归还': 'return_time',
    # 手术类型
    '手术类型': 'surgery_type',
    '手术': 'surgery_type',
    'surgery_type': 'surgery_type',
    'SurgeryType': 'surgery_type',
    '类型': 'surgery_type',
    # 主刀医生
    '主刀医生': 'surgeon',
    '医生': 'surgeon',
    'surgeon': 'surgeon',
    'Surgeon': 'surgeon',
    '主刀': 'surgeon',
}


def _normalize_field_name(col: str, alias_map: Dict[str, str]) -> str:
    """将列名标准化（尝试匹配别名映射）"""
    col = col.strip()
    if col in alias_map:
        return alias_map[col]
    # 尝试忽略大小写和空格的匹配
    col_lower = col.lower().replace(' ', '').replace('_', '')
    for alias, standard in alias_map.items():
        alias_norm = alias.lower().replace(' ', '').replace('_', '')
        if col_lower == alias_norm:
            return standard
    return col  # 返回原始列名


def _map_dataframe_columns(df: pd.DataFrame, alias_map: Dict[str, str]) -> pd.DataFrame:
    """将 DataFrame 的列名标准化"""
    rename_dict = {}
    unmapped_cols = []
    for col in df.columns:
        normalized = _normalize_field_name(col, alias_map)
        if normalized != col:
            rename_dict[col] = normalized
        elif normalized not in alias_map.values() and normalized not in ['Unnamed']:
            unmapped_cols.append(col)
    df = df.rename(columns=rename_dict)
    return df, unmapped_cols


def _row_to_cssd_record(row: Dict[str, Any]) -> Optional[CSSDRecord]:
    """将一行数据转换为 CSSDRecord 对象"""
    try:
        batch_id = str(row.get('batch_id', '')).strip()
        if not batch_id or batch_id == 'nan':
            return None

        def parse_time(val: Any) -> Any:
            if pd.isna(val):
                return None
            return parse_timestamp(val)

        return CSSDRecord(
            batch_id=batch_id,
            item_count=int(row['item_count']) if row.get('item_count') and not pd.isna(row['item_count']) else 0,
            recovery_time=parse_time(row.get('recovery_time')),
            classification_time=parse_time(row.get('classification_time')),
            clean_start_time=parse_time(row.get('clean_start_time')),
            clean_end_time=parse_time(row.get('clean_end_time')),
            disinfect_start_time=parse_time(row.get('disinfect_start_time')),
            disinfect_end_time=parse_time(row.get('disinfect_end_time')),
            dry_start_time=parse_time(row.get('dry_start_time')),
            dry_end_time=parse_time(row.get('dry_end_time')),
            packaging_time=parse_time(row.get('packaging_time')),
            sterilize_start_time=parse_time(row.get('sterilize_start_time')),
            sterilize_end_time=parse_time(row.get('sterilize_end_time')),
            sterilize_temp=float(row['sterilize_temp']) if row.get('sterilize_temp') and not pd.isna(row['sterilize_temp']) else None,
            sterilize_pressure=float(row['sterilize_pressure']) if row.get('sterilize_pressure') and not pd.isna(row['sterilize_pressure']) else None,
            issue_time=parse_time(row.get('issue_time')),
            operator=str(row['operator']).strip() if row.get('operator') and not pd.isna(row['operator']) else None,
        )
    except Exception:
        return None


def _row_to_surgery_record(row: Dict[str, Any]) -> Optional[SurgeryRecord]:
    """将一行数据转换为 SurgeryRecord 对象"""
    try:
        batch_id = str(row.get('batch_id', '')).strip()
        if not batch_id or batch_id == 'nan':
            return None

        def parse_time(val: Any) -> Any:
            if pd.isna(val):
                return None
            return parse_timestamp(val)

        return SurgeryRecord(
            batch_id=batch_id,
            patient_id=str(row.get('patient_id', '')).strip() if row.get('patient_id') and not pd.isna(row['patient_id']) else '',
            surgery_room=str(row['surgery_room']).strip() if row.get('surgery_room') and not pd.isna(row['surgery_room']) else None,
            pickup_time=parse_time(row.get('pickup_time')),
            return_time=parse_time(row.get('return_time')),
            surgery_type=str(row['surgery_type']).strip() if row.get('surgery_type') and not pd.isna(row['surgery_type']) else None,
            surgeon=str(row['surgeon']).strip() if row.get('surgeon') and not pd.isna(row['surgeon']) else None,
        )
    except Exception:
        return None


class CSSDDataLoader:
    """CSSD 批处理记录加载器"""

    def __init__(self):
        self.unmapped_columns: List[str] = []
        self._load_warnings: List[str] = []

    @property
    def load_warnings(self) -> List[str]:
        """返回加载过程中的警告信息"""
        return self._load_warnings

    def _check_critical_fields(self, df: pd.DataFrame) -> None:
        """检查关键字段是否能够匹配，输出警告信息"""
        self._load_warnings.clear()

        # 关键字段及其标准名
        critical_fields = {
            'batch_id': '批次号',
            'recovery_time': '回收时间',
            'issue_time': '发放时间',
        }

        # 获取标准化后的列名
        standardized_cols = set()
        for col in df.columns:
            normalized = _normalize_field_name(col, CSSD_FIELD_ALIASES)
            standardized_cols.add(normalized)

        # 检查每个关键字段
        missing_fields = []
        for field, display_name in critical_fields.items():
            if field not in standardized_cols:
                missing_fields.append(display_name)
                # 查找可能的相似列名
                similar = self._find_similar_columns(field, list(df.columns))
                if similar:
                    self._load_warnings.append(
                        f"  建议检查列名是否匹配: {', '.join(similar)}"
                    )

        if missing_fields:
            self._load_warnings.insert(0, f"警告：关键字段未识别 [{', '.join(missing_fields)}]，可能无法正确加载数据")

    def _find_similar_columns(self, target_field: str, columns: List[str]) -> List[str]:
        """查找与目标字段名相似的列名（作为建议）"""
        suggestions = []
        target_lower = target_field.lower().replace('_', '').replace(' ', '')

        for col in columns:
            col_lower = col.lower().replace('_', '').replace(' ', '')
            # 检查是否有部分匹配
            if target_lower in col_lower or col_lower in target_lower:
                suggestions.append(col)
            # 检查关键中文字符匹配
            if '批' in col or '号' in col or 'id' in col_lower:
                if target_field == 'batch_id':
                    suggestions.append(col)
            if '回收' in col or '时间' in col:
                if target_field in ['recovery_time', 'issue_time']:
                    suggestions.append(col)
            if '发放' in col or '时间' in col:
                if target_field == 'issue_time':
                    suggestions.append(col)

        return list(set(suggestions))[:5]  # 最多返回5个建议

    def load_from_csv(self, file_path: str) -> List[CSSDRecord]:
        """
        从 CSV 文件加载 CSSD 记录

        Args:
            file_path: CSV 文件路径

        Returns:
            CSSDRecord 列表
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        df = pd.read_csv(file_path, encoding='utf-8-sig')
        # 检查关键字段匹配情况，输出警告
        self._check_critical_fields(df)
        df, self.unmapped_columns = _map_dataframe_columns(df, CSSD_FIELD_ALIASES)

        records = []
        for _, row in df.iterrows():
            record = _row_to_cssd_record(row.to_dict())
            if record is not None:
                records.append(record)

        logger.info(f"[data_loader] CSSD数据加载完成: 文件={file_path}, 记录数={len(records)}")
        return records

    def load_from_excel(self, file_path: str, sheet: int = 0) -> List[CSSDRecord]:
        """
        从 Excel 文件加载 CSSD 记录

        Args:
            file_path: Excel 文件路径
            sheet: 工作表索引，默认为 0

        Returns:
            CSSDRecord 列表
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        df = pd.read_excel(file_path, sheet_name=sheet)
        # 检查关键字段匹配情况，输出警告
        self._check_critical_fields(df)
        df, self.unmapped_columns = _map_dataframe_columns(df, CSSD_FIELD_ALIASES)

        records = []
        for _, row in df.iterrows():
            record = _row_to_cssd_record(row.to_dict())
            if record is not None:
                records.append(record)

        logger.info(f"[data_loader] CSSD数据加载完成: 文件={file_path}, 记录数={len(records)}")
        return records

    def load_from_dir(self, dir_path: str) -> List[CSSDRecord]:
        """
        从目录批量加载 CSSD 记录（合并目录下所有 CSV/Excel 文件）

        Args:
            dir_path: 目录路径

        Returns:
            合并后的 CSSDRecord 列表
        """
        dir_path = Path(dir_path)
        if not dir_path.is_dir():
            raise NotADirectoryError(f"不是有效目录: {dir_path}")

        all_records: List[CSSDRecord] = []
        files = list(dir_path.glob("*.csv")) + list(dir_path.glob("*.xlsx")) + list(dir_path.glob("*.xls"))
        if not files:
            raise FileNotFoundError(f"目录中没有找到 CSV/Excel 文件: {dir_path}")

        for f in sorted(files):
            suffix = f.suffix.lower()
            if suffix == '.csv':
                records = self.load_from_csv(str(f))
            else:
                records = self.load_from_excel(str(f))
            all_records.extend(records)

        logger.info(f"[data_loader] CSSD目录批量加载完成: 目录={dir_path}, 总记录数={len(all_records)}")
        return all_records

        return all_records

    def detect_columns(self, file_path: str) -> List[str]:
        """
        检测文件中的所有列名

        Args:
            file_path: 文件路径（CSV 或 Excel）

        Returns:
            列名列表
        """
        file_path = Path(file_path)
        suffix = file_path.suffix.lower()

        if suffix == '.csv':
            df = pd.read_csv(file_path, encoding='utf-8-sig')
        elif suffix in ['.xlsx', '.xls']:
            df = pd.read_excel(file_path)
        else:
            raise ValueError(f"不支持的文件格式: {suffix}")

        return list(df.columns)


class SurgeryDataLoader:
    """手术室领用记录加载器"""

    def __init__(self):
        self.unmapped_columns: List[str] = []
        self._load_warnings: List[str] = []

    @property
    def load_warnings(self) -> List[str]:
        """返回加载过程中的警告信息"""
        return self._load_warnings

    def _check_critical_fields(self, df: pd.DataFrame) -> None:
        """检查关键字段是否能够匹配，输出警告信息"""
        self._load_warnings.clear()

        # 关键字段及其标准名
        critical_fields = {
            'batch_id': '批次号',
            'pickup_time': '领用时间',
            'return_time': '归还时间',
        }

        # 获取标准化后的列名
        standardized_cols = set()
        for col in df.columns:
            normalized = _normalize_field_name(col, SURGERY_FIELD_ALIASES)
            standardized_cols.add(normalized)

        # 检查每个关键字段
        missing_fields = []
        for field, display_name in critical_fields.items():
            if field not in standardized_cols:
                missing_fields.append(display_name)
                # 查找可能的相似列名
                similar = self._find_similar_columns(field, list(df.columns))
                if similar:
                    self._load_warnings.append(
                        f"  建议检查列名是否匹配: {', '.join(similar)}"
                    )

        if missing_fields:
            self._load_warnings.insert(0, f"警告：关键字段未识别 [{', '.join(missing_fields)}]，可能无法正确加载数据")

    def _find_similar_columns(self, target_field: str, columns: List[str]) -> List[str]:
        """查找与目标字段名相似的列名（作为建议）"""
        suggestions = []
        target_lower = target_field.lower().replace('_', '').replace(' ', '')

        for col in columns:
            col_lower = col.lower().replace('_', '').replace(' ', '')
            # 检查是否有部分匹配
            if target_lower in col_lower or col_lower in target_lower:
                suggestions.append(col)
            # 检查关键中文字符匹配
            if '批' in col or '号' in col or 'id' in col_lower:
                if target_field == 'batch_id':
                    suggestions.append(col)
            if '领用' in col or '领取' in col or '时间' in col:
                if target_field in ['pickup_time', 'return_time']:
                    suggestions.append(col)
            if '归还' in col or '时间' in col:
                if target_field == 'return_time':
                    suggestions.append(col)

        return list(set(suggestions))[:5]  # 最多返回5个建议

    def load_from_csv(self, file_path: str) -> List[SurgeryRecord]:
        """
        从 CSV 文件加载手术室领用记录

        Args:
            file_path: CSV 文件路径

        Returns:
            SurgeryRecord 列表
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        df = pd.read_csv(file_path, encoding='utf-8-sig')
        # 检查关键字段匹配情况，输出警告
        self._check_critical_fields(df)
        df, self.unmapped_columns = _map_dataframe_columns(df, SURGERY_FIELD_ALIASES)

        records = []
        for _, row in df.iterrows():
            record = _row_to_surgery_record(row.to_dict())
            if record is not None:
                records.append(record)

        return records

    def load_from_excel(self, file_path: str, sheet: int = 0) -> List[SurgeryRecord]:
        """
        从 Excel 文件加载手术室领用记录

        Args:
            file_path: Excel 文件路径
            sheet: 工作表索引，默认为 0

        Returns:
            SurgeryRecord 列表
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        df = pd.read_excel(file_path, sheet_name=sheet)
        # 检查关键字段匹配情况，输出警告
        self._check_critical_fields(df)
        df, self.unmapped_columns = _map_dataframe_columns(df, SURGERY_FIELD_ALIASES)

        records = []
        for _, row in df.iterrows():
            record = _row_to_surgery_record(row.to_dict())
            if record is not None:
                records.append(record)

        logger.info(f"[data_loader] 手术室数据加载完成: 文件={file_path}, 记录数={len(records)}")
        return records

    def load_from_dir(self, dir_path: str) -> List[SurgeryRecord]:
        """
        从目录批量加载手术室记录（合并目录下所有 CSV/Excel 文件）

        Args:
            dir_path: 目录路径

        Returns:
            合并后的 SurgeryRecord 列表
        """
        dir_path = Path(dir_path)
        if not dir_path.is_dir():
            raise NotADirectoryError(f"不是有效目录: {dir_path}")

        all_records: List[SurgeryRecord] = []
        files = list(dir_path.glob("*.csv")) + list(dir_path.glob("*.xlsx")) + list(dir_path.glob("*.xls"))
        if not files:
            raise FileNotFoundError(f"目录中没有找到 CSV/Excel 文件: {dir_path}")

        for f in sorted(files):
            suffix = f.suffix.lower()
            if suffix == '.csv':
                records = self.load_from_csv(str(f))
            else:
                records = self.load_from_excel(str(f))
            all_records.extend(records)

        logger.info(f"[data_loader] 手术室目录批量加载完成: 目录={dir_path}, 总记录数={len(all_records)}")
        return all_records

    def detect_columns(self, file_path: str) -> List[str]:
        """
        检测文件中的所有列名

        Args:
            file_path: 文件路径（CSV 或 Excel）

        Returns:
            列名列表
        """
        file_path = Path(file_path)
        suffix = file_path.suffix.lower()

        if suffix == '.csv':
            df = pd.read_csv(file_path, encoding='utf-8-sig')
        elif suffix in ['.xlsx', '.xls']:
            df = pd.read_excel(file_path)
        else:
            raise ValueError(f"不支持的文件格式: {suffix}")

        return list(df.columns)


def validate_records(cssd_records: List[CSSDRecord], surgery_records: List[SurgeryRecord]) -> Dict[str, Any]:
    """
    验证加载的记录数据

    Args:
        cssd_records: CSSD 记录列表
        surgery_records: 手术室记录列表

    Returns:
        验证结果字典，包含各类型的记录数和验证消息
    """
    result = {
        'valid': True,
        'cssd_count': len(cssd_records),
        'surgery_count': len(surgery_records),
        'cssd_without_batch_id': 0,
        'surgery_without_batch_id': 0,
        'cssd_without_recovery_time': 0,
        'cssd_without_issue_time': 0,
        'surgery_without_return_time': 0,
        'messages': []
    }

    # 检查 CSSD 记录
    for record in cssd_records:
        if not record.batch_id:
            result['cssd_without_batch_id'] += 1
            result['valid'] = False
        if not record.recovery_time:
            result['cssd_without_recovery_time'] += 1
        if not record.issue_time:
            result['cssd_without_issue_time'] += 1

    # 检查手术室记录
    for record in surgery_records:
        if not record.batch_id:
            result['surgery_without_batch_id'] += 1
            result['valid'] = False
        if not record.return_time:
            result['surgery_without_return_time'] += 1

    if result['cssd_without_batch_id'] > 0:
        result['messages'].append(f"警告：{result['cssd_without_batch_id']} 条 CSSD 记录缺少批次号")
    if result['surgery_without_batch_id'] > 0:
        result['messages'].append(f"警告：{result['surgery_without_batch_id']} 条手术室记录缺少批次号")
    if result['cssd_without_recovery_time'] > 0:
        result['messages'].append(f"提示：{result['cssd_without_recovery_time']} 条 CSSD 记录缺少回收时间")
    if result['cssd_without_issue_time'] > 0:
        result['messages'].append(f"提示：{result['cssd_without_issue_time']} 条 CSSD 记录缺少发放时间")
    if result['surgery_without_return_time'] > 0:
        result['messages'].append(f"提示：{result['surgery_without_return_time']} 条手术室记录缺少归还时间")

    return result
