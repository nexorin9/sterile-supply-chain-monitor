"""
复用器械再处理时间缺口监控 - 数据加载模块测试
"""

import pytest
from pathlib import Path
from datetime import datetime

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.sterile_supply_chain.data_loader import (
    CSSDDataLoader,
    SurgeryDataLoader,
    _normalize_field_name,
    _map_dataframe_columns,
    CSSD_FIELD_ALIASES,
    SURGERY_FIELD_ALIASES,
)
from src.sterile_supply_chain.models import CSSDRecord, SurgeryRecord


class TestFieldNormalization:
    """测试字段名标准化"""

    def test_normalize_exact_match(self):
        """测试精确匹配"""
        assert _normalize_field_name('批次号', CSSD_FIELD_ALIASES) == 'batch_id'
        assert _normalize_field_name('batch_id', CSSD_FIELD_ALIASES) == 'batch_id'

    def test_normalize_alias(self):
        """测试别名映射"""
        assert _normalize_field_name('批号', CSSD_FIELD_ALIASES) == 'batch_id'
        assert _normalize_field_name('包号', CSSD_FIELD_ALIASES) == 'batch_id'
        assert _normalize_field_name('灭菌批号', CSSD_FIELD_ALIASES) == 'batch_id'

    def test_normalize_case_insensitive(self):
        """测试大小写不敏感"""
        assert _normalize_field_name('BATCH_ID', CSSD_FIELD_ALIASES) == 'batch_id'
        assert _normalize_field_name('BatchID', CSSD_FIELD_ALIASES) == 'batch_id'

    def test_normalize_unmapped(self):
        """测试未映射字段返回原名"""
        assert _normalize_field_name('未知字段', CSSD_FIELD_ALIASES) == '未知字段'


class TestCSSDDataLoader:
    """测试 CSSD 数据加载器"""

    def test_cssd_field_aliases_coverage(self):
        """测试 CSSD 字段别名覆盖率"""
        # 主要字段应有多个别名
        assert '批次号' in CSSD_FIELD_ALIASES
        assert '批号' in CSSD_FIELD_ALIASES
        assert '包号' in CSSD_FIELD_ALIASES
        assert 'batch_id' in CSSD_FIELD_ALIASES

    def test_cssd_loader_initialization(self):
        """测试加载器初始化"""
        loader = CSSDDataLoader()
        assert loader.unmapped_columns == []

    def test_surgery_field_aliases_coverage(self):
        """测试手术室字段别名覆盖率"""
        assert '批次号' in SURGERY_FIELD_ALIASES
        assert 'batch_id' in SURGERY_FIELD_ALIASES
        assert 'patient_id' in SURGERY_FIELD_ALIASES
        assert '领用时间' in SURGERY_FIELD_ALIASES
        assert '归还时间' in SURGERY_FIELD_ALIASES

    def test_surgery_loader_initialization(self):
        """测试手术室加载器初始化"""
        loader = SurgeryDataLoader()
        assert loader.unmapped_columns == []


class TestCSSDRecordCreation:
    """测试 CSSD 记录创建"""

    def test_cssd_record_basic(self):
        """测试基本记录创建"""
        record = CSSDRecord(
            batch_id='BATCH001',
            item_count=10,
            recovery_time=datetime(2024, 1, 1, 8, 0, 0),
            issue_time=datetime(2024, 1, 1, 14, 0, 0),
        )
        assert record.batch_id == 'BATCH001'
        assert record.item_count == 10
        assert record.recovery_time == datetime(2024, 1, 1, 8, 0, 0)
        assert record.issue_time == datetime(2024, 1, 1, 14, 0, 0)

    def test_cssd_record_optional_fields(self):
        """测试可选字段"""
        record = CSSDRecord(
            batch_id='BATCH002',
            clean_start_time=datetime(2024, 1, 1, 9, 0, 0),
            clean_end_time=datetime(2024, 1, 1, 9, 30, 0),
            sterilize_temp=134.5,
            sterilize_pressure=0.22,
        )
        assert record.batch_id == 'BATCH002'
        assert record.clean_start_time == datetime(2024, 1, 1, 9, 0, 0)
        assert record.clean_end_time == datetime(2024, 1, 1, 9, 30, 0)
        assert record.sterilize_temp == 134.5
        assert record.sterilize_pressure == 0.22


class TestSurgeryRecordCreation:
    """测试手术室记录创建"""

    def test_surgery_record_basic(self):
        """测试基本记录创建"""
        record = SurgeryRecord(
            batch_id='BATCH001',
            patient_id='P001',
            surgery_room='OR-01',
            pickup_time=datetime(2024, 1, 1, 10, 0, 0),
            return_time=datetime(2024, 1, 1, 12, 0, 0),
        )
        assert record.batch_id == 'BATCH001'
        assert record.patient_id == 'P001'
        assert record.surgery_room == 'OR-01'
        assert record.pickup_time == datetime(2024, 1, 1, 10, 0, 0)
        assert record.return_time == datetime(2024, 1, 1, 12, 0, 0)

    def test_surgery_record_optional_fields(self):
        """测试可选字段"""
        record = SurgeryRecord(
            batch_id='BATCH002',
            patient_id='P002',
            surgery_type='心脏外科',
            surgeon='张医生',
        )
        assert record.batch_id == 'BATCH002'
        assert record.patient_id == 'P002'
        assert record.surgery_type == '心脏外科'
        assert record.surgeon == '张医生'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
