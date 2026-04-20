# 复用器械再处理时间缺口监控器

## 项目背景

消毒供应中心（CSSD）负责复用器械的清洗、消毒、灭菌处理，其处理质量直接关系到院感防控和患者安全。WS 310-2016《医院消毒供应中心》规范了复用器械再处理的时间窗口要求，但在实际运营中，存在以下痛点：

- 手术室器械使用后回收不及时
- 清洗、消毒、灭菌各环节时间记录离散
- 难以快速识别「总处理时间低于国家规范最低要求」的可疑批次
- 信息科与CSSD、院感科之间缺乏可读的台账式整改清单

本工具以**器械批次号为主键**，关联消毒供应中心批处理记录与手术室器械领用记录，自动枚举违规批次，输出Ledger式台账清单。

## 核心功能

1. **数据关联引擎**：以batch_id为主键，串联「患者A使用结束→清洗消毒灭菌完成→患者B使用开始」全流程
2. **违规检测引擎**：纯规则引擎，对照WS 310-2016时间窗口参数，检测8类违规
3. **中式台账输出**：Ledger格式清单，支持CSV/Excel/HTML/JSON多格式导出
4. **统计摘要**：按月/周统计违规趋势，按科室/器械包类型统计分布

## 技术架构

项目采用四层架构设计：

```
┌─────────────────────────────────────────────────────┐
│  展示层（Web / CLI）                                  │
│  web/index.html（ECharts图表）│ cli_main.py（Click）  │
├─────────────────────────────────────────────────────┤
│  接口层（Flask REST API）                             │
│  /api/upload │ /api/analyze │ /api/ledger            │
│  /api/summary │ /api/trend │ /api/export            │
├─────────────────────────────────────────────────────┤
│  引擎层（业务逻辑）                                    │
│  linker.py（数据关联）│ validator.py（违规检测）        │
│  ledger.py（台账生成）│ summary.py（统计分析）        │
├─────────────────────────────────────────────────────┤
│  数据层（读取与解析）                                  │
│  data_loader.py（CSV/Excel）│ time_utils.py（时间）    │
│  config.py（YAML配置）│ models.py（数据模型）          │
└─────────────────────────────────────────────────────┘

data/               # 示例数据和生成器
data/cssd_sample.csv        # CSSD批处理示例数据（300条）
data/surgery_sample.csv    # 手术室领用示例数据（500条）
data/generate_sample_data.py # 示例数据生成器
src/
  sterile_supply_chain/
    __init__.py
    config.py       # ProcessingConfig dataclass + load_config()
    models.py       # CSSDRecord, SurgeryRecord, ProcessedBatch, ViolationType
    time_utils.py   # parse_timestamp, calculate_duration_minutes, check_violations
    data_loader.py  # CSSDDataLoader, SurgeryDataLoader（字段别名自动映射）
    linker.py       # link_records, build_chains, unlinked_*
    validator.py    # validate_batch, validate_all_batches, violation_summary
    ledger.py       # LedgerEntry, format_ledger_*, save_to_*
    summary.py      # violation_trend, overall_stats, generate_summary_*
    cli.py          # Click CLI（analyze / report / summary / show-columns）
    web.py          # Flask REST API
cli_main.py         # CLI 入口（python cli_main.py --help）
web/
  index.html        # Web单页应用（文件上传 + Ledger表格 + ECharts图表）
config.yaml         # 时间窗口参数配置（WS 310-2016）
requirements.txt    # Python依赖
```

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 生成示例数据

```bash
python data/generate_sample_data.py
```

### CLI 分析

```bash
# 分析并输出违规Ledger
python cli_main.py analyze --cssd data/cssd_sample.csv --surgery data/surgery_sample.csv

# 生成Excel台账报告
python cli_main.py report --cssd data/cssd_sample.csv --surgery data/surgery_sample.csv --output data/test_report.html --format html

# 输出统计摘要
python cli_main.py summary --cssd data/cssd_sample.csv --surgery data/surgery_sample.csv
```

### Web 服务

```bash
python -m sterile_supply_chain.web
# 浏览器访问 http://localhost:5000
```

## CLI 命令参考

### analyze — 分析违规 Ledger

```bash
python cli_main.py analyze --cssd data/cssd_sample.csv --surgery data/surgery_sample.csv [选项]
```

| 参数 | 说明 |
|------|------|
| `--cssd <文件路径>` | CSSD批处理记录文件（CSV/Excel），必需 |
| `--surgery <文件路径>` | 手术室领用记录文件（CSV/Excel），必需 |
| `--output <文件路径>` | 输出文件路径，默认输出到标准输出 |
| `--format <格式>` | 输出格式：text（默认）/csv/excel/json/html |
| `--violation-type <类型>` | 只输出指定违规类型，如 `TOTAL_TIME_SHORT` |
| `--config <文件路径>` | 指定配置文件路径（默认 config.yaml） |
| `--verbose` | 显示详细加载和分析过程信息 |

**输出示例**：`python cli_main.py analyze --cssd cssd.csv --surgery surg.csv --violation-type TOTAL_TIME_SHORT`

### report — 生成台账报告

```bash
python cli_main.py report --cssd <文件> --surgery <文件> --output <文件> --format <格式> [选项]
```

| 参数 | 说明 |
|------|------|
| `--cssd <文件路径>` | CSSD批处理记录文件，必需 |
| `--surgery <文件路径>` | 手术室领用记录文件，必需 |
| `--output <文件路径>` | 输出文件路径（支持 .xlsx/.html/.csv/.json），必需 |
| `--format <格式>` | 报告格式：excel（默认）/html/csv/json |
| `--violation-type <类型>` | 只包含指定违规类型 |
| `--config <文件路径>` | 指定配置文件路径 |
| `--verbose` | 显示详细过程信息 |

### summary — 统计摘要

```bash
python cli_main.py summary --cssd <文件> --surgery <文件> [选项]
```

| 参数 | 说明 |
|------|------|
| `--cssd <文件路径>` | CSSD批处理记录文件，必需 |
| `--surgery <文件路径>` | 手术室领用记录文件，必需 |
| `--period <周期>` | 统计周期：month（默认）/week |
| `--trend` | 显示月度/周度违规趋势数据 |
| `--config <文件路径>` | 指定配置文件路径 |
| `--verbose` | 显示详细过程信息 |

### show-columns — 查看文件列名

```bash
python cli_main.py show-columns --cssd <文件>
python cli_main.py show-columns --surgery <文件>
```

帮助用户核对 CSV/Excel 文件列名与系统预设别名是否匹配。

## Web 服务说明

启动服务后浏览器访问 `http://localhost:5000`（默认端口5000；若被占用则自动切换到5001）。

主要功能：
- 文件上传：上传 CSSD 批处理文件和手术室领用文件
- 执行分析：点击「分析」调用 `/api/analyze`，返回违规 Ledger
- 台账查看：表格展示违规明细，支持按类型筛选和搜索
- 统计摘要：展示合规率、高频违规类型、违规趋势图（ECharts 折线图+饼图）
- 导出报告：下载 CSV/Excel/HTML 格式台账

## 配置文件说明

时间窗口参数定义在 `config.yaml`，基于 WS 310-2016：

| 参数 | 默认值 | 说明 |
|------|--------|------|
| recovery_to_clean_max | 120 min | 器械回收后到清洗开始最长等待 |
| clean_min | 30 min | 清洗最小时间 |
| disinfect_min | 30 min | 消毒最小时间 |
| sterilize_min | 30 min | 灭菌最小时间 |
| dry_min | 20 min | 干燥最小时间 |
| total_processing_min | 360 min | 总处理时间下限（从回收到发放） |

## 违规类型

| 违规类型 | 说明 |
|----------|------|
| RECOVERY_TO_CLEAN_DELAY | 回收到清洗等待超时 |
| CLEAN_TIME_SHORT | 清洗时间不足 |
| DISINFECT_TIME_SHORT | 消毒时间不足 |
| STERILIZE_TIME_SHORT | 灭菌时间不足 |
| DRY_TIME_SHORT | 干燥时间不足 |
| TOTAL_TIME_SHORT | 总处理时间不足 |
| STERILIZE_TEMP_LOW | 灭菌温度不达标 |
| STERILIZE_PRESSURE_LOW | 灭菌压力不达标 |

## 示例数据字段说明

### CSSD 批处理记录 (cssd_sample.csv)

| 字段 | 说明 |
|------|------|
| batch_id | 器械包批次号 |
| item_count | 器械数量 |
| recovery_time | 回收时间 |
| classify_time | 分类时间 |
| clean_start/clean_end | 清洗开始/结束时间 |
| disinfect_start/disinfect_end | 消毒开始/结束时间 |
| dry_start/dry_end | 干燥开始/结束时间 |
| pack_time | 包装时间 |
| sterilize_start/sterilize_end | 灭菌开始/结束时间 |
| sterilize_temp | 灭菌温度 |
| sterilize_pressure | 灭菌压力 |
| release_time | 发放时间 |
| operator | 操作者 |

### 手术室领用记录 (surgery_sample.csv)

| 字段 | 说明 |
|------|------|
| batch_id | 器械包批次号 |
| patient_id | 患者ID |
| operating_room | 手术间 |
| pickup_time | 领用时间 |
| return_time | 归还时间 |
| surgery_type | 手术类型 |
| surgeon | 主刀医生 |

## 适用场景

- 信息科：监控集成平台中CSSD与手术室数据一致性
- 消毒供应中心：自查再处理时间合规性
- 院感科：获取整改清单，开展飞行检查前自查
- 医务科：了解全院复用器械处理质量整体情况

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
