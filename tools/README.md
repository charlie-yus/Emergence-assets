# 本科论文实用自检小工具（`tools/`）

全部脚本只依赖 Python 3（`prose_lint.py` 零外部依赖，`check_numbers.py` 需 `pandas`），克隆后直接运行：

| 工具 | 什么时候用 | 命令示例 |
|---|---|---|
| `check_numbers.py` | 第 9 / 13 / 16 步：核对正文里每个带小数的数字是否都能在结果表 CSV 里找到 | `python3 tools/check_numbers.py 草稿.md 结果目录` |
| `prose_lint.py`（配 `prose_metrics.py`、`prose_cliches.json`） | 第 13 步：一键扫段落等长单调、超长句、AI 套话、过强因果词与防御开头 | `python3 tools/prose_lint.py --input 草稿.md --profile cn_top` |

> 需要高阶论文 CI（`check_numbers_ci.py` / `table_gen.py`）、文本防假零与盲审信度（`corpus_integrity` / `sampling` / `reliability`）、预分析计划模板及 R 现代计量模板（TOST / Oster / Sun–Abraham / CS / HonestDiD / 事件研究）？请前往独立进阶仓库 [Emergence-Pro/tools](https://github.com/charlie-yus/Emergence-Pro/tree/main/tools)。
