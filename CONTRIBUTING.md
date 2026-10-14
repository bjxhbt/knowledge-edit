# 贡献指南

感谢关注信恒知枢社区版！欢迎以 Issue 与 Pull Request 参与共建。

## 开始之前

- 开发环境搭建见 [README「本地开发」](README.md#本地开发)；
- 社区版固定 `editor,ai` 模块组合，企业模块（协同/知识库/嵌入等）不在社区包内，
  涉及模块边界的设计请先提 Issue 讨论。

## 提交 Issue

- 功能缺陷：附复现步骤、期望行为、实际行为、环境（浏览器/部署方式/版本 tag）；
- 功能建议：说明使用场景与预期收益；
- 安全漏洞：**勿公开提交**，见 [SECURITY.md](SECURITY.md)。

## Pull Request 流程

1. Fork 仓库并从 `main` 拉出特性分支（`feat/xxx`、`fix/xxx`）；
2. 每个提交保持单一主题，提交信息用 `type(scope): summary` 格式
   （`feat` / `fix` / `docs` / `refactor` / `chore`）；
3. 确保本地检查全绿：
   - 前端：`npm run lint`、`npm run typecheck`、`npm test`（vue-tsc 需 0 error）；
   - 后端：`ruff check`、相关 `pytest`；
4. 发起 PR 指向 `main`，描述改动内容与验证方式；CI 全绿后等待评审。

## 代码约定

- 界面图标统一使用 Lucide（`lucide-vue-next`），不新增 Element Plus 图标；
- 新增配置字段需同步前端 `api/modules` 类型与 `.env.example` 模板；
- Python 侧遵循 `pyproject.toml` 的 ruff 规则集，新代码不得引入规则豁免。

## 许可

提交即表示你同意以 [MIT](LICENSE) 许可贡献这些内容。
