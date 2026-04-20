"""
复用器械再处理时间缺口监控 - CLI主命令
使用 Click 框架实现命令行接口
"""

import sys
import time
import click
from pathlib import Path
from typing import Optional, List

from .config import load_config, ProcessingConfig
from .data_loader import CSSDDataLoader, SurgeryDataLoader
from .linker import link_records, build_chains, get_unlinked_records
from .validator import validate_all_batches, validate_batch, get_violations_by_type, sort_violations_by_severity
from .models import ProcessedBatch, ViolationType
from .ledger import (
    create_ledger_entries_from_batches,
    format_ledger_text,
    save_to_csv,
    save_to_excel,
    save_to_json,
    save_to_html,
)
from .summary import generate_summary_text, generate_summary_dict, get_violation_trend_series
from .logger import setup_logger, get_logger


# 全局选项上下文
class GlobalContext:
    """全局上下文，存储共享参数"""
    def __init__(self):
        self.config_path: Optional[str] = None
        self.verbose: bool = False
        self.output_dir: Optional[str] = None
        self.config: Optional[ProcessingConfig] = None


pass_context = click.make_pass_decorator(GlobalContext, ensure=True)


def load_data(cssd_path: Optional[str], surgery_path: Optional[str], ctx: GlobalContext,
              cssd_dir: Optional[str] = None, surgery_dir: Optional[str] = None):
    """
    加载并关联数据，支持单文件和目录批量加载

    Args:
        cssd_path: CSSD 文件路径（与 cssd_dir 二选一）
        surgery_path: 手术室文件路径（与 surgery_dir 二选一）
        ctx: 全局上下文
        cssd_dir: CSSD 文件目录（批量加载）
        surgery_dir: 手术室文件目录（批量加载）

    Returns:
        (batches, cssd_records, surgery_records, violation_details)
    """
    # 加载配置
    config = load_config(ctx.config_path)
    ctx.config = config

    if ctx.verbose:
        click.echo(f"正在加载配置文件: {ctx.config_path or '默认配置'}")

    # 加载 CSSD 数据（目录优先）
    cssd_loader = CSSDDataLoader()
    if cssd_dir:
        if ctx.verbose:
            click.echo(f"批量加载 CSSD 目录: {cssd_dir}")
        cssd_records = cssd_loader.load_from_dir(cssd_dir)
    elif cssd_path:
        cssd_suffix = Path(cssd_path).suffix.lower()
        if cssd_suffix == '.csv':
            cssd_records = cssd_loader.load_from_csv(cssd_path)
        else:
            cssd_records = cssd_loader.load_from_excel(cssd_path)
    else:
        raise ValueError("必须提供 --cssd 或 --cssd-dir 参数")

    if ctx.verbose:
        click.echo(f"已加载 {len(cssd_records)} 条 CSSD 记录")

    # 输出加载警告（如果有）
    if cssd_loader.load_warnings:
        for warning in cssd_loader.load_warnings:
            click.echo(warning, err=True)

    # 加载手术室数据（目录优先）
    surgery_loader = SurgeryDataLoader()
    if surgery_dir:
        if ctx.verbose:
            click.echo(f"批量加载手术室目录: {surgery_dir}")
        surgery_records = surgery_loader.load_from_dir(surgery_dir)
    elif surgery_path:
        surgery_suffix = Path(surgery_path).suffix.lower()
        if surgery_suffix == '.csv':
            surgery_records = surgery_loader.load_from_csv(surgery_path)
        else:
            surgery_records = surgery_loader.load_from_excel(surgery_path)
    else:
        raise ValueError("必须提供 --surgery 或 --surgery-dir 参数")

    if ctx.verbose:
        click.echo(f"已加载 {len(surgery_records)} 条手术室记录")

    # 输出加载警告（如果有）
    if surgery_loader.load_warnings:
        for warning in surgery_loader.load_warnings:
            click.echo(warning, err=True)

    # 关联记录
    batches = build_chains(cssd_records, surgery_records)

    if ctx.verbose:
        click.echo(f"已关联 {len(batches)} 个批次")

    # 验证违规
    violation_details = validate_all_batches(batches, config)

    if ctx.verbose:
        click.echo(f"发现 {len(violation_details)} 条违规记录")

    return batches, cssd_records, surgery_records, violation_details


@click.group()
@click.option('--config', '-c', 'config_path', default=None,
              help='配置文件路径（YAML格式）')
@click.option('--verbose', '-v', is_flag=True, default=False,
              help='显示详细输出')
@click.option('--output-dir', '-o', 'output_dir', default=None,
              help='输出目录路径')
@click.pass_context
def cli(ctx, config_path: Optional[str], verbose: bool, output_dir: Optional[str]):
    """
    复用器械再处理时间缺口监控 - CLI工具

    用于分析消毒供应中心(CSSD)批处理记录与手术室器械领用记录，
    检测器械再处理时间缺口，输出违规Ledger清单。
    """
    # 初始化全局上下文
    ctx.obj = GlobalContext()
    ctx.obj.config_path = config_path
    ctx.obj.verbose = verbose
    ctx.obj.output_dir = output_dir

    # 初始化日志系统
    log_dir = output_dir if output_dir else None
    setup_logger(
        name="sterile_supply_chain",
        log_dir=log_dir,
        verbose=verbose
    )


@cli.command()
@click.option('--cssd', '-i', 'cssd_path', default=None,
              help='CSSD批处理记录文件路径（CSV或Excel）')
@click.option('--cssd-dir', 'cssd_dir', default=None,
              help='CSSD批处理记录目录（批量读取目录下所有CSV/Excel文件并合并）')
@click.option('--surgery', '-s', 'surgery_path', default=None,
              help='手术室器械领用记录文件路径（CSV或Excel）')
@click.option('--surgery-dir', 'surgery_dir', default=None,
              help='手术室器械领用记录目录（批量读取目录下所有CSV/Excel文件并合并）')
@click.option('--output', '-O', 'output_path', default=None,
              help='输出文件路径（默认输出到stdout）')
@click.option('--format', '-f', 'output_format', default='text',
              type=click.Choice(['text', 'csv', 'excel', 'json', 'html']),
              help='输出格式（默认text）')
@click.option('--violation-type', '-t', 'violation_type', default=None,
              help='按违规类型过滤（如 TOTAL_TIME_SHORT）')
@click.option('--show-unlinked', is_flag=True, default=False,
              help='显示未关联数据')
@click.pass_context
def analyze(ctx: click.Context, cssd_path: Optional[str], cssd_dir: Optional[str],
           surgery_path: Optional[str], surgery_dir: Optional[str],
           output_path: Optional[str], output_format: str, violation_type: Optional[str],
           show_unlinked: bool):
    """
    分析CSSD和手术室记录，输出违规Ledger

    示例：
        sterile-chain analyze --cssd data/cssd.csv --surgery data/surgery.csv
        sterile-chain analyze -i data/cssd.csv -s data/surgery.csv -f csv -o violations.csv
        sterile-chain analyze --cssd-dir data/cssd/ --surgery-dir data/surgery/
    """
    # 检查必要参数
    if not cssd_path and not cssd_dir:
        click.echo("错误: 必须提供 --cssd 或 --cssd-dir 参数之一", err=True)
        sys.exit(1)
    if not surgery_path and not surgery_dir:
        click.echo("错误: 必须提供 --surgery 或 --surgery-dir 参数之一", err=True)
        sys.exit(1)

    # 获取日志器并记录开始
    logger = get_logger()
    start_time = time.time()
    logger.info(f"[analyze] 分析开始: CSSD={cssd_path or cssd_dir}, 手术室={surgery_path or surgery_dir}")

    # 加载数据
    try:
        batches, cssd_records, surgery_records, violation_details = load_data(
            cssd_path, surgery_path, ctx.obj, cssd_dir=cssd_dir, surgery_dir=surgery_dir
        )
    except FileNotFoundError as e:
        click.echo(f"错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"错误: 数据加载失败 - {e}", err=True)
        sys.exit(1)

    # 按违规类型过滤
    if violation_type:
        try:
            vtype = ViolationType[violation_type]
            violation_details = get_violations_by_type(violation_details, vtype)
            if ctx.obj.verbose:
                click.echo(f"已过滤违规类型: {violation_type}，剩余 {len(violation_details)} 条")
        except KeyError:
            click.echo(f"错误: 无效的违规类型 '{violation_type}'", err=True)
            click.echo(f"可用类型: {', '.join(v.value for v in ViolationType)}", err=True)
            sys.exit(1)

    # 按严重程度排序
    violation_details = sort_violations_by_severity(violation_details)

    # 创建 Ledger 条目
    ledger_entries = create_ledger_entries_from_batches(batches, [v.to_dict() for v in violation_details])

    # 输出结果
    if output_format == 'text':
        text_output = format_ledger_text(ledger_entries)
        if output_path:
            Path(output_path).write_text(text_output, encoding='utf-8')
            click.echo(f"已保存到: {output_path}")
        else:
            click.echo(text_output)
    else:
        if not output_path:
            # 根据格式生成默认文件名
            suffix = output_format
            if output_format == 'excel':
                suffix = 'xlsx'
            output_path = f"violations.{suffix}"

        if output_format == 'csv':
            save_to_csv(ledger_entries, output_path)
        elif output_format == 'excel':
            save_to_excel(ledger_entries, output_path)
        elif output_format == 'json':
            save_to_json(ledger_entries, output_path)
        elif output_format == 'html':
            save_to_html(ledger_entries, output_path)

        click.echo(f"已保存到: {output_path}")

    # 输出统计摘要
    if ctx.obj.verbose:
        total_batches = len(batches)
        violating_batches = len(set(v.batch_id for v in violation_details))
        compliance_rate = (total_batches - violating_batches) / total_batches * 100 if total_batches > 0 else 0
        click.echo(f"\n统计：共 {total_batches} 批次，{len(violation_details)} 条违规，合规率 {compliance_rate:.1f}%")

    # 记录分析完成
    duration = time.time() - start_time
    logger.info(f"[analyze] 分析完成: 耗时={duration:.2f}秒, 违规条目={len(violation_details)}, 输出={output_path or 'stdout'}")

    # 显示未关联数据
    if show_unlinked:
        unlinked = get_unlinked_records(cssd_records, surgery_records)
        unlinked_cssd = unlinked['unlinked_cssd']
        unlinked_surgery = unlinked['unlinked_surgery']

        click.echo(f"\n{'=' * 60}")
        click.echo("未关联数据")
        click.echo(f"{'=' * 60}")

        if unlinked_cssd:
            click.echo(f"\n未关联 CSSD 记录（共 {len(unlinked_cssd)} 条）：")
            for r in unlinked_cssd[:20]:  # 最多显示20条
                issue_str = r.issue_time.strftime('%Y-%m-%d %H:%M') if r.issue_time else 'N/A'
                recovery_str = r.recovery_time.strftime('%Y-%m-%d %H:%M') if r.recovery_time else 'N/A'
                click.echo(f"  {r.batch_id}: 回收={recovery_str}, 发放={issue_str}")
            if len(unlinked_cssd) > 20:
                click.echo(f"  ... 还有 {len(unlinked_cssd) - 20} 条记录")
        else:
            click.echo("\n未关联 CSSD 记录：无")

        if unlinked_surgery:
            click.echo(f"\n未关联手术室记录（共 {len(unlinked_surgery)} 条）：")
            for r in unlinked_surgery[:20]:  # 最多显示20条
                pickup_str = r.pickup_time.strftime('%Y-%m-%d %H:%M') if r.pickup_time else 'N/A'
                return_str = r.return_time.strftime('%Y-%m-%d %H:%M') if r.return_time else 'N/A'
                click.echo(f"  {r.batch_id}: 患者={r.patient_id}, 手术间={r.surgery_room}, 领用={pickup_str}, 归还={return_str}")
            if len(unlinked_surgery) > 20:
                click.echo(f"  ... 还有 {len(unlinked_surgery) - 20} 条记录")
        else:
            click.echo("\n未关联手术室记录：无")


@cli.command()
@click.option('--cssd', '-i', 'cssd_path', required=True,
              help='CSSD批处理记录文件路径（CSV或Excel）')
@click.option('--surgery', '-s', 'surgery_path', required=True,
              help='手术室器械领用记录文件路径（CSV或Excel）')
@click.option('--output', '-O', 'output_path', required=True,
              help='输出报告文件路径')
@click.option('--format', '-f', 'output_format', default='html',
              type=click.Choice(['excel', 'html']),
              help='报告格式（默认html）')
@click.option('--violation-type', '-t', 'violation_type', default=None,
              help='按违规类型过滤')
@click.pass_context
def report(ctx: click.Context, cssd_path: str, surgery_path: str,
          output_path: str, output_format: str, violation_type: Optional[str]):
    """
    生成违规台账报告（Excel或HTML格式）

    示例：
        sterile-chain report --cssd data/cssd.csv --surgery data/surgery.csv -O report.html
        sterile-chain report -i data/cssd.csv -s data/surgery.csv -O report.xlsx -f excel
    """
    # 加载数据
    try:
        batches, cssd_records, surgery_records, violation_details = load_data(cssd_path, surgery_path, ctx.obj)
    except FileNotFoundError as e:
        click.echo(f"错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"错误: 数据加载失败 - {e}", err=True)
        sys.exit(1)

    # 按违规类型过滤
    if violation_type:
        try:
            vtype = ViolationType[violation_type]
            violation_details = get_violations_by_type(violation_details, vtype)
        except KeyError:
            click.echo(f"错误: 无效的违规类型 '{violation_type}'", err=True)
            sys.exit(1)

    # 按严重程度排序
    violation_details = sort_violations_by_severity(violation_details)

    # 创建 Ledger 条目
    ledger_entries = create_ledger_entries_from_batches(batches, [v.to_dict() for v in violation_details])

    # 生成报告
    if output_format == 'excel':
        save_to_excel(ledger_entries, output_path)
    else:
        save_to_html(ledger_entries, output_path)

    click.echo(f"报告已生成: {output_path}")
    click.echo(f"共 {len(ledger_entries)} 条违规记录")


@cli.command()
@click.option('--cssd', '-i', 'cssd_path', required=True,
              help='CSSD批处理记录文件路径（CSV或Excel）')
@click.option('--surgery', '-s', 'surgery_path', required=True,
              help='手术室器械领用记录文件路径（CSV或Excel）')
@click.option('--period', '-p', 'period', default='month',
              type=click.Choice(['month', 'week']),
              help='趋势统计周期（默认month）')
@click.option('--trend', is_flag=True, default=False,
              help='显示月度趋势数据')
@click.pass_context
def summary(ctx: click.Context, cssd_path: str, surgery_path: str,
            period: str, trend: bool):
    """
    输出统计摘要（总体概况、违规分布、趋势）

    示例：
        sterile-chain summary --cssd data/cssd.csv --surgery data/surgery.csv
        sterile-chain summary -i data/cssd.csv -s data/surgery.csv --trend
    """
    # 加载数据
    try:
        batches, cssd_records, surgery_records, violation_details = load_data(cssd_path, surgery_path, ctx.obj)
    except FileNotFoundError as e:
        click.echo(f"错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"错误: 数据加载失败 - {e}", err=True)
        sys.exit(1)

    # 生成统计摘要
    summary_text = generate_summary_text(batches, ctx.obj.config, period)
    click.echo(summary_text)

    # 如果指定了 --trend，显示月度趋势数据
    if trend:
        trend_data = get_violation_trend_series(batches, ctx.obj.config, period)
        click.echo("\n【月度违规趋势】")
        click.echo(f"时间范围: {', '.join(trend_data.get('xAxis_data', []))}")
        click.echo(f"违规类型: {', '.join(trend_data.get('violation_types', []))}")
        for series in trend_data.get('series_data', []):
            type_name = series.get('name', series.get('name', 'Unknown'))
            data = series.get('data', [])
            click.echo(f"  {type_name}: {data}")


@cli.command()
@click.argument('file_path')
@click.pass_context
def show_columns(ctx: click.Context, file_path: str):
    """
    显示CSV/Excel文件的列名，帮助用户核对字段映射

    示例：
        sterile-chain show-columns data/cssd.csv
    """
    cssd_loader = CSSDDataLoader()
    surgery_loader = SurgeryDataLoader()

    suffix = Path(file_path).suffix.lower()
    is_cssd = True

    try:
        if suffix == '.csv':
            columns = cssd_loader.detect_columns(file_path)
        else:
            columns = cssd_loader.detect_columns(file_path)
    except Exception:
        try:
            columns = surgery_loader.detect_columns(file_path)
            is_cssd = False
        except Exception as e:
            click.echo(f"错误: 无法读取文件 - {e}", err=True)
            sys.exit(1)

    file_type = "CSSD" if is_cssd else "手术室"
    click.echo(f"{file_type}文件列名：")
    for col in columns:
        click.echo(f"  - {col}")


if __name__ == '__main__':
    cli()