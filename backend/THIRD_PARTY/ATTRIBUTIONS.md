# Third-party attributions

本文件登记所有移植自外部开源项目的代码。每次新增移植必须同步更新。

## RAGFlow (Apache-2.0)

- 上游仓库：https://github.com/infiniflow/ragflow
- 上游版本基线：v0.27.0 @ ec9c08d（2026-08-19 发布；官方对 issue #17202 的修复包含在该版本中）
- 许可证全文：./Apache-2.0.txt（自上游仓库根目录 LICENSE 原样复制）
- 移植范围：分块核心算法（编号正则族 / 树形合并 / 预算合并 / QA 配对 / 邮件解析），见《tmp/doc-Q3/20260831_RAGFlow分块能力移植技术方案.md》

| 本项目文件 | 上游源文件 | 移植内容 | 本地修改概要 |
|---|---|---|---|
| app/services/parsing/patterns.py | rag/nlp/__init__.py | BULLET_PATTERN 正则族、bullets_category、not_bullet | 扩展中文公文编号模式；丢弃 QUESTION_PATTERN / qbullets_category（本地 qa 走文件路径，无调用方） |
| app/services/parsing/merge.py | rag/nlp/__init__.py | naive_merge / tree_merge / hierarchical_merge / Node 类 | tree_merge 补尺寸兜底（上游 PR #18668 未合入）；剥离 ES 字段；字符计数替代 token |
| app/services/parsing/strategies/qa.py | rag/app/qa.py | Excel/CSV 两列解析、问题栈算法、标题层级识别、rmPrefix | 砍 PDF 版面路径；去掉 ES 字段与 tokenize |
| app/services/parsing/strategies/email.py | rag/app/email.py | eml 解析、头部前缀、字符集降级链 | 附件失败记日志（原为静默）；邮件头过滤降噪 |
| app/services/parsing/strategies/hierarchical.py | rag/app/naive.py + rag/app/laws.py + rag/app/book.py | 编排逻辑（编号探测分流、深度选择、降级链） | 自研编排层，不含逐字上游代码；核心算法在 merge.py |

补充说明：tree_merge / hierarchical_merge / naive_merge 的版权头与逐条修改说明见各文件头部 "Ported and modified from RAGFlow ... Modifications:" 段。hierarchical_merge 初次移植时遗漏上游 L1150-1151 的下标转文本转换，已修复并在 merge.py 文件头登记。
