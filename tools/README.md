# 科研自动化核验与实证脚手架（`tools/`）

全部脚本均为**独立、零私有路径依赖**的通用开源工具，克隆后即可直接运行。

## 一、论文质检与出表 CI（Python 3 标准库，零外部依赖）

| 文件 | 适用阶段 | 用法示例 |
|---|---|---|
| `check_numbers.py` | 第 9/13/16 步（快速对数） | `python3 tools/check_numbers.py 草稿.md 结果目录` |
| `check_numbers_ci.py` | 投稿 / 终稿 CI（含冻结文件 SHA-256 与禁用词拦截） | `python3 tools/check_numbers_ci.py --config ci_config.json --out-md report.md` |
| `table_gen.py` | 从标准结果 CSV 一键出 `AMJ / JFE / 中文国标(cn_gb)` Markdown + LaTeX 三线表 | `python3 tools/table_gen.py --input res.csv --style cn_gb --title "表1 基准回归" --out-md t1.md --out-tex t1.tex` |
| `prose_lint.py`（配 `prose_metrics.py`、`prose_cliches.json`） | 写作与去 AI 味（检段长单调窗口、长句、过强因果词、防御开头、套话、理论段缺引） | `python3 tools/prose_lint.py --input 草稿.md --profile auto --out-md prose.md` |

> **提醒**：`prose_lint.py` 是启发式编辑体检，无法识别中文句式杂糅；终稿仍须由主写作模型＋作者本人通读首句与过渡段。

## 二、文本挖掘“防假零”与盲审信度审计（Python：`numpy` / `pandas`）

| 文件 | 解决什么问题 | 核心函数 |
|---|---|---|
| `corpus_integrity.py` | 防止缺失/扫描版空文本（`<500` 字）被静默填成 `0` 污染回归；核查子章节命中 ≤ 全文命中 | `clean_anti_false_zero()`、`audit_corpus_integrity()` |
| `sampling.py` | 无放回分层逆概率加权（IPW）抽样（自动拦阻单样本孤立层）＋ 盲审负对照题包生成 | `stratified_sample()`、`build_negative_control_pool()` |
| `reliability.py` | Krippendorff's α（名义/定序/定距）、Cohen's κ、稀有类 Wilson 95% 区间与患病率偏误、分歧仲裁表导出 | `krippendorff_alpha()`、`cohens_kappa()`、`rare_class_audit()`、`export_adjudication_sheet()` |

## 三、预分析计划模板与 R 现代计量模板

| 文件 | 适用场景 | 依赖 R 包 |
|---|---|---|
| `templates/TEMPLATE_pre_analysis_plan.md` | 跑全套回归前冻结假设、识别方程、TOST/Oster/HonestDiD 门槛与止损规则 | — |
| `econ_templates/equivalence_tost.R` | “不显著 ≠ 无效应”：TOST 双单侧等价检验与批量表 | `data.table` |
| `econ_templates/sensitivity_oster.R` | Oster (2019) 完整矩方程 $\delta$ ＋ Cinelli–Hazlett (2020) $RV_q$ | `fixest` |
| `econ_templates/causal_did_suite.R` | Sun–Abraham ＋ Callaway–Sant'Anna ＋ HonestDiD 崩溃点二分求解 | `data.table`, `fixest`, `did`, `HonestDiD` |
| `econ_templates/panel_and_event_study.R` | 日历年精确滞后关联（防非平衡面板 `shift` 错位）、OLS/PPML 面板回归、多因子事件研究（含 Kolari–Pynnönen 截面相关检验与 Corrado 秩检验） | `data.table`, `fixest`（事件研究仅需基础 R） |
