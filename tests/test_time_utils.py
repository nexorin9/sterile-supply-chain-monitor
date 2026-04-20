"""
时间戳解析工具函数 - 单元测试
"""

import pytest
from datetime import datetime, timedelta

from src.sterile_supply_chain.time_utils import (
    parse_timestamp,
    calculate_duration_minutes,
    calculate_interval_hours,
    calculate_total_processing_time,
)
from src.sterile_supply_chain.models import CSSDRecord


class TestParseTimestamp:
    """测试 parse_timestamp 函数"""

    def test_parse_standard_format(self):
        """测试标准格式 YYYY-MM-DD HH:MM:SS"""
        result = parse_timestamp("2024-01-15 14:30:00")
        assert result == datetime(2024, 1, 15, 14, 30, 0)

    def test_parse_slash_format(self):
        """测试斜杠格式 YYYY/MM/DD HH:MM:SS"""
        result = parse_timestamp("2024/01/15 14:30:00")
        assert result == datetime(2024, 1, 15, 14, 30, 0)

    def test_parse_date_only(self):
        """测试只有日期"""
        result = parse_timestamp("2024-01-15")
        assert result == datetime(2024, 1, 15, 0, 0, 0)

    def test_parse_none(self):
        """测试 None 输入"""
        result = parse_timestamp(None)
        assert result is None

    def test_parse_datetime_object(self):
        """测试 datetime 对象输入"""
        dt = datetime(2024, 1, 15, 14, 30, 0)
        result = parse_timestamp(dt)
        assert result == dt

    def test_parse_invalid_string(self):
        """测试无效字符串"""
        result = parse_timestamp("not a date")
        assert result is None


class TestCalculateDurationMinutes:
    """测试 calculate_duration_minutes 函数"""

    def test_standard_duration(self):
        """测试标准时长计算"""
        start = datetime(2024, 1, 15, 10, 0, 0)
        end = datetime(2024, 1, 15, 11, 30, 0)
        result = calculate_duration_minutes(start, end)
        assert result == 90.0

    def test_string_timestamps(self):
        """测试字符串时间戳"""
        result = calculate_duration_minutes("2024-01-15 10:00:00", "2024-01-15 11:30:00")
        assert result == 90.0

    def test_cross_day_duration(self):
        """测试跨天时长"""
        start = datetime(2024, 1, 15, 22, 0, 0)
        end = datetime(2024, 1, 16, 7, 0, 0)
        result = calculate_duration_minutes(start, end)
        assert result == 540.0

    def test_none_inputs(self):
        """测试 None 输入"""
        result = calculate_duration_minutes(None, "2024-01-15 11:30:00")
        assert result is None
        result = calculate_duration_minutes("2024-01-15 10:00:00", None)
        assert result is None

    def test_reversed_times(self):
        """测试时间倒置"""
        start = datetime(2024, 1, 15, 11, 30, 0)
        end = datetime(2024, 1, 15, 10, 0, 0)
        result = calculate_duration_minutes(start, end)
        assert result is None


class TestCalculateIntervalHours:
    """测试 calculate_interval_hours 函数"""

    def test_standard_interval(self):
        """测试标准间隔"""
        result = calculate_interval_hours("2024-01-15 10:00:00", "2024-01-15 14:00:00")
        assert result == 4.0

    def test_overnight_interval(self):
        """测试跨夜间隔"""
        result = calculate_interval_hours("2024-01-15 22:00:00", "2024-01-16 06:00:00")
        assert result == 8.0


class TestCalculateTotalProcessingTime:
    """测试 calculate_total_processing_time 函数"""

    def test_complete_record(self):
        """测试完整记录"""
        record = CSSDRecord(
            batch_id="BATCH001",
            recovery_time=datetime(2024, 1, 15, 8, 0, 0),
            issue_time=datetime(2024, 1, 15, 14, 0, 0),
        )
        result = calculate_total_processing_time(record)
        assert result == 360.0

    def test_missing_recovery_time(self):
        """测试缺少回收时间"""
        record = CSSDRecord(
            batch_id="BATCH001",
            issue_time=datetime(2024, 1, 15, 14, 0, 0),
        )
        result = calculate_total_processing_time(record)
        assert result is None

    def test_missing_issue_time(self):
        """测试缺少发放时间"""
        record = CSSDRecord(
            batch_id="BATCH001",
            recovery_time=datetime(2024, 1, 15, 8, 0, 0),
        )
        result = calculate_total_processing_time(record)
        assert result is None
