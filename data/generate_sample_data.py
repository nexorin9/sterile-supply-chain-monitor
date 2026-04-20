"""
示例数据生成器
生成模拟CSSD批处理记录和手术室领用记录，用于本地测试
包含正常批次（80%）和违规批次（20%，含各类违规类型）
"""

import random
import csv
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Tuple

# 固定随机种子，便于复现
random.seed(42)

# 配置参数（与 config.yaml 一致）
RECOVERY_TO_CLEAN_MAX = 120.0  # 分钟
CLEAN_MIN = 10.0
DISINFECT_MIN = 15.0
STERILIZE_MIN = 30.0
DRY_MIN = 30.0
TOTAL_PROCESS_MIN = 240.0  # 4小时
STERILIZE_TEMP_MIN = 134.0
STERILIZE_PRESSURE_MIN = 0.21

# 手术间列表
SURGERY_ROOMS = ['手术室1', '手术室2', '手术室3', '手术室4', '手术室5',
                 '手术室6', '手术室7', '手术室8', 'ICU手术室', '急诊手术室']

# 手术类型列表
SURGERY_TYPES = ['腹腔镜胆囊切除术', '阑尾切除术', '结肠癌根治术', '胃癌根治术',
                 '乳腺癌改良根治术', '甲状腺全切术', '肺叶切除术', '髋关节置换术',
                 '膝关节置换术', '脊柱减压融合术', '剖宫产术', '子宫切除术',
                 '经皮肾镜取石术', '输尿管镜碎石术', '白内障超声乳化术']

# 医生列表
SURgeons = ['张医生', '李医生', '王医生', '刘医生', '陈医生', '杨医生',
            '黄医生', '赵医生', '孙医生', '周医生', '吴医生', '郑医生']

# 操作者列表
OPERATORS = ['操作员A', '操作员B', '操作员C', '操作员D', '操作员E',
             '操作员F', '操作员G', '操作员H']


def random_timestamp(base_date: datetime, days_range: int = 30,
                     hours_range: int = 24) -> datetime:
    """生成随机时间戳"""
    delta_days = random.randint(0, days_range)
    delta_hours = random.randint(0, hours_range)
    delta_minutes = random.randint(0, 59)
    return base_date + timedelta(days=delta_days, hours=delta_hours,
                                  minutes=delta_minutes)


def generate_normal_cssd_record(batch_id: str, base_time: datetime) -> dict:
    """生成正常的CSSD记录"""
    # 各环节时间（正常范围内）
    recovery_time = base_time

    # 回收后0.5-2小时内分类
    classification_time = recovery_time + timedelta(
        minutes=random.uniform(10, 60))

    # 清洗时间 10-20分钟
    clean_duration = random.uniform(CLEAN_MIN, CLEAN_MIN + 10)
    clean_start_time = classification_time
    clean_end_time = clean_start_time + timedelta(minutes=clean_duration)

    # 消毒时间 15-30分钟
    disinfect_duration = random.uniform(DISINFECT_MIN, DISINFECT_MIN + 15)
    disinfect_start_time = clean_end_time + timedelta(minutes=random.uniform(1, 5))
    disinfect_end_time = disinfect_start_time + timedelta(minutes=disinfect_duration)

    # 干燥时间 30-60分钟
    dry_duration = random.uniform(DRY_MIN, DRY_MIN + 30)
    dry_start_time = disinfect_end_time + timedelta(minutes=random.uniform(1, 3))
    dry_end_time = dry_start_time + timedelta(minutes=dry_duration)

    # 包装时间
    packaging_time = dry_end_time + timedelta(minutes=random.uniform(5, 15))

    # 灭菌时间 30-60分钟，温度压力正常
    sterilize_duration = random.uniform(STERILIZE_MIN, STERILIZE_MIN + 30)
    sterilize_start_time = packaging_time + timedelta(minutes=random.uniform(1, 5))
    sterilize_end_time = sterilize_start_time + timedelta(minutes=sterilize_duration)
    sterilize_temp = random.uniform(134.0, 137.0)  # 正常温度
    sterilize_pressure = random.uniform(0.21, 0.25)  # 正常压力

    # 灭菌后冷却存放
    storage_duration = random.uniform(30, 60)
    issue_time = sterilize_end_time + timedelta(minutes=storage_duration)

    # 总处理时间应 >= 240分钟
    total_minutes = (issue_time - recovery_time).total_seconds() / 60
    if total_minutes < TOTAL_PROCESS_MIN:
        # 延长灭菌后存放时间
        issue_time = issue_time + timedelta(minutes=TOTAL_PROCESS_MIN - total_minutes)

    return {
        'batch_id': batch_id,
        'item_count': random.randint(5, 50),
        'recovery_time': recovery_time.strftime('%Y-%m-%d %H:%M:%S'),
        'classification_time': classification_time.strftime('%Y-%m-%d %H:%M:%S'),
        'clean_start_time': clean_start_time.strftime('%Y-%m-%d %H:%M:%S'),
        'clean_end_time': clean_end_time.strftime('%Y-%m-%d %H:%M:%S'),
        'disinfect_start_time': disinfect_start_time.strftime('%Y-%m-%d %H:%M:%S'),
        'disinfect_end_time': disinfect_end_time.strftime('%Y-%m-%d %H:%M:%S'),
        'dry_start_time': dry_start_time.strftime('%Y-%m-%d %H:%M:%S'),
        'dry_end_time': dry_end_time.strftime('%Y-%m-%d %H:%M:%S'),
        'packaging_time': packaging_time.strftime('%Y-%m-%d %H:%M:%S'),
        'sterilize_start_time': sterilize_start_time.strftime('%Y-%m-%d %H:%M:%S'),
        'sterilize_end_time': sterilize_end_time.strftime('%Y-%m-%d %H:%M:%S'),
        'sterilize_temp': round(sterilize_temp, 2),
        'sterilize_pressure': round(sterilize_pressure, 4),
        'issue_time': issue_time.strftime('%Y-%m-%d %H:%M:%S'),
        'operator': random.choice(OPERATORS),
    }


def generate_violation_cssd_record(batch_id: str, base_time: datetime,
                                   violation_types: List[str]) -> dict:
    """生成带违规的CSSD记录"""
    record = generate_normal_cssd_record(batch_id, base_time)

    for vtype in violation_types:
        if vtype == 'TOTAL_TIME_SHORT':
            # 总处理时间不足：缩短各环节时间
            record['issue_time'] = (
                datetime.strptime(record['recovery_time'], '%Y-%m-%d %H:%M:%S')
                + timedelta(minutes=random.uniform(120, 200))
            ).strftime('%Y-%m-%d %H:%M:%S')

        elif vtype == 'RECOVERY_TO_CLEAN_DELAY':
            # 回收到清洗等待超时
            recovery_dt = datetime.strptime(
                record['recovery_time'], '%Y-%m-%d %H:%M:%S')
            record['classification_time'] = (
                recovery_dt + timedelta(minutes=random.uniform(130, 300))
            ).strftime('%Y-%m-%d %H:%M:%S')
            # 重新计算清洗开始时间
            new_clean_start = datetime.strptime(
                record['classification_time'], '%Y-%m-%d %H:%M:%S') + timedelta(minutes=5)
            record['clean_start_time'] = new_clean_start.strftime('%Y-%m-%d %H:%M:%S')

        elif vtype == 'CLEAN_TIME_SHORT':
            # 清洗时间不足
            clean_start = datetime.strptime(
                record['clean_start_time'], '%Y-%m-%d %H:%M:%S')
            record['clean_end_time'] = (
                clean_start + timedelta(minutes=random.uniform(3, 8))
            ).strftime('%Y-%m-%d %H:%M:%S')

        elif vtype == 'DISINFECT_TIME_SHORT':
            # 消毒时间不足
            disinfect_start = datetime.strptime(
                record['disinfect_start_time'], '%Y-%m-%d %H:%M:%S')
            record['disinfect_end_time'] = (
                disinfect_start + timedelta(minutes=random.uniform(5, 12))
            ).strftime('%Y-%m-%d %H:%M:%S')

        elif vtype == 'STERILIZE_TIME_SHORT':
            # 灭菌时间不足
            sterilize_start = datetime.strptime(
                record['sterilize_start_time'], '%Y-%m-%d %H:%M:%S')
            record['sterilize_end_time'] = (
                sterilize_start + timedelta(minutes=random.uniform(15, 25))
            ).strftime('%Y-%m-%d %H:%M:%S')

        elif vtype == 'DRY_TIME_SHORT':
            # 干燥时间不足
            dry_start = datetime.strptime(
                record['dry_start_time'], '%Y-%m-%d %H:%M:%S')
            record['dry_end_time'] = (
                dry_start + timedelta(minutes=random.uniform(10, 25))
            ).strftime('%Y-%m-%d %H:%M:%S')

        elif vtype == 'STERILIZE_TEMP_LOW':
            # 灭菌温度不达标
            record['sterilize_temp'] = random.uniform(128.0, 133.5)

        elif vtype == 'STERILIZE_PRESSURE_LOW':
            # 灭菌压力不达标
            record['sterilize_pressure'] = random.uniform(0.15, 0.20)

    return record


def generate_surgery_record(batch_id: str, pickup_time: datetime,
                           is_return: bool = True) -> dict:
    """生成手术室领用记录"""
    if is_return:
        # 归还记录
        patient_id = f"PT{random.randint(100000, 999999)}"
        surgery_room = random.choice(SURGERY_ROOMS)
        surgery_type = random.choice(SURGERY_TYPES)
        surgeon = random.choice(SURgeons)

        # 领用时间早于归还
        pickup = pickup_time - timedelta(hours=random.uniform(1, 4))
        return_time = pickup_time

        return {
            'batch_id': batch_id,
            'patient_id': patient_id,
            'surgery_room': surgery_room,
            'pickup_time': pickup.strftime('%Y-%m-%d %H:%M:%S'),
            'return_time': return_time.strftime('%Y-%m-%d %H:%M:%S'),
            'surgery_type': surgery_type,
            'surgeon': surgeon,
        }
    else:
        # 领用记录（CSSD发放后）
        patient_id = f"PT{random.randint(100000, 999999)}"
        surgery_room = random.choice(SURGERY_ROOMS)
        surgery_type = random.choice(SURGERY_TYPES)
        surgeon = random.choice(SURgeons)

        pickup = pickup_time
        # 手术时间1-3小时后归还
        return_time = pickup + timedelta(hours=random.uniform(1, 3))

        return {
            'batch_id': batch_id,
            'patient_id': patient_id,
            'surgery_room': surgery_room,
            'pickup_time': pickup.strftime('%Y-%m-%d %H:%M:%S'),
            'return_time': return_time.strftime('%Y-%m-%d %H:%M:%S'),
            'surgery_type': surgery_type,
            'surgeon': surgeon,
        }


def generate_sample_data(output_dir: str = '.', num_cssd: int = 300,
                          num_surgeries: int = 500):
    """
    生成示例数据

    Args:
        output_dir: 输出目录
        num_cssd: CSSD记录数量
        num_surgeries: 手术室记录数量
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # 基础时间（用于生成数据的时间范围）
    base_date = datetime(2026, 3, 1, 8, 0, 0)  # 从2026年3月1日开始

    # 违规类型列表（每条记录随机选1-2种违规）
    VIOLATION_TYPES = [
        'TOTAL_TIME_SHORT',
        'RECOVERY_TO_CLEAN_DELAY',
        'CLEAN_TIME_SHORT',
        'DISINFECT_TIME_SHORT',
        'STERILIZE_TIME_SHORT',
        'DRY_TIME_SHORT',
        'STERILIZE_TEMP_LOW',
        'STERILIZE_PRESSURE_LOW',
    ]

    # 预先生成批次ID列表
    # 约80%正常，20%违规
    num_violation = int(num_cssd * 0.2)
    num_normal = num_cssd - num_violation

    # 为每个批次生成时间链关系
    cssd_records = []
    surgery_records = []

    # 生成CSSD记录
    all_batch_ids = []

    # 先生成违规批次
    for i in range(num_violation):
        batch_id = f"B{i+1:04d}"  # B0001, B0002, ...
        all_batch_ids.append(batch_id)
        base_time = random_timestamp(base_date, days_range=30)

        # 随机选择1-2种违规类型
        num_violations = random.randint(1, 2)
        selected_violations = random.sample(VIOLATION_TYPES, num_violations)

        record = generate_violation_cssd_record(batch_id, base_time,
                                                selected_violations)
        cssd_records.append(record)

    # 再生成正常批次
    for i in range(num_normal):
        batch_id = f"B{num_violation + i + 1:04d}"
        all_batch_ids.append(batch_id)
        base_time = random_timestamp(base_date, days_range=30)
        record = generate_normal_cssd_record(batch_id, base_time)
        cssd_records.append(record)

    # 打乱顺序（让正常和违规混合）
    random.shuffle(cssd_records)

    # 为每个CSSD批次生成手术室记录
    # 每个批次生成2条手术记录：1条归还记录 + 1条领用记录
    # 有时一个器械包会在一天内多次使用，所以可能有多对

    # 先创建batch_id到CSSD record的映射
    cssd_by_batch = {r['batch_id']: r for r in cssd_records}

    # 为每个CSSD批次生成1-2对手术记录
    batch_use_count = {bid: 0 for bid in all_batch_ids}

    for _ in range(num_surgeries // 2):
        # 随机选择一个批次
        batch_id = random.choice(all_batch_ids)
        cssd_record = cssd_by_batch[batch_id]
        batch_use_count[batch_id] += 1

        # 如果该批次使用次数过多，跳过
        if batch_use_count[batch_id] > 3:
            continue

        # 生成归还记录（使用结束后归还到CSSD）
        return_time = datetime.strptime(
            cssd_record['recovery_time'], '%Y-%m-%d %H:%M:%S')
        return_record = generate_surgery_record(
            batch_id, return_time, is_return=True)
        surgery_records.append(return_record)

        # 生成领用记录（CSSD发放后被下一个患者使用）
        # 使用时间在CSSD发放时间之后1-7天
        issue_time = datetime.strptime(
            cssd_record['issue_time'], '%Y-%m-%d %H:%M:%S')
        # 发放后1-7天被使用
        pickup_time = issue_time + timedelta(days=random.randint(1, 7),
                                             hours=random.randint(0, 12))
        pickup_record = generate_surgery_record(
            batch_id, pickup_time, is_return=False)
        surgery_records.append(pickup_record)

    # 如果手术记录不足，补充一些
    while len(surgery_records) < num_surgeries:
        batch_id = random.choice(all_batch_ids)
        cssd_record = cssd_by_batch[batch_id]
        issue_time = datetime.strptime(
            cssd_record['issue_time'], '%Y-%m-%d %H:%M:%S')
        pickup_time = issue_time + timedelta(days=random.randint(1, 7),
                                             hours=random.randint(0, 12))
        record = generate_surgery_record(batch_id, pickup_time, is_return=False)
        surgery_records.append(record)

    # 打乱手术记录顺序
    random.shuffle(surgery_records)

    # 写入CSV文件
    cssd_fieldnames = [
        'batch_id', 'item_count',
        'recovery_time', 'classification_time',
        'clean_start_time', 'clean_end_time',
        'disinfect_start_time', 'disinfect_end_time',
        'dry_start_time', 'dry_end_time',
        'packaging_time',
        'sterilize_start_time', 'sterilize_end_time',
        'sterilize_temp', 'sterilize_pressure',
        'issue_time', 'operator'
    ]

    surgery_fieldnames = [
        'batch_id', 'patient_id', 'surgery_room',
        'pickup_time', 'return_time',
        'surgery_type', 'surgeon'
    ]

    cssd_file = output_path / 'cssd_sample.csv'
    surgery_file = output_path / 'surgery_sample.csv'

    with open(cssd_file, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=cssd_fieldnames)
        writer.writeheader()
        writer.writerows(cssd_records)

    with open(surgery_file, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=surgery_fieldnames)
        writer.writeheader()
        writer.writerows(surgery_records)

    print(f"生成完成：")
    print(f"  CSSD记录: {len(cssd_records)} 条 -> {cssd_file}")
    print(f"  手术室记录: {len(surgery_records)} 条 -> {surgery_file}")

    # 统计违规情况
    violation_counts = {}
    for record in cssd_records:
        batch_id = record['batch_id']
        # 判断该记录是否有违规
        recovery_time = datetime.strptime(
            record['recovery_time'], '%Y-%m-%d %H:%M:%S')
        issue_time = datetime.strptime(
            record['issue_time'], '%Y-%m-%d %H:%M:%S')
        total_time = (issue_time - recovery_time).total_seconds() / 60

        violations = []
        if total_time < TOTAL_PROCESS_MIN:
            violations.append('TOTAL_TIME_SHORT')
        if record['sterilize_temp'] < STERILIZE_TEMP_MIN:
            violations.append('STERILIZE_TEMP_LOW')
        if record['sterilize_pressure'] < STERILIZE_PRESSURE_MIN:
            violations.append('STERILIZE_PRESSURE_LOW')

        for v in violations:
            violation_counts[v] = violation_counts.get(v, 0) + 1

    print(f"\n违规统计（实际检测到）：")
    for vtype, count in sorted(violation_counts.items()):
        print(f"  {vtype}: {count} 条")

    return cssd_file, surgery_file


if __name__ == '__main__':
    # 生成示例数据
    cssd_file, surgery_file = generate_sample_data('.', num_cssd=300,
                                                     num_surgeries=500)
    print(f"\n示例数据已生成，可使用以下命令测试：")
    print(f"  python cli_main.py analyze --cssd {cssd_file} --surgery {surgery_file}")