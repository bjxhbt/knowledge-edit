# 信恒知枢（XH Knowledge Hub）

开源文档工作台：**文档编辑、表格编辑、AI 辅助写作**，本地部署、数据完全自持。

[![官网](https://img.shields.io/badge/官网-www.bjxhbt.com%2Fzhishu%2Fword-be3a26?style=flat-square)](https://www.bjxhbt.com/zhishu/word)
[![在线体验](https://img.shields.io/badge/在线体验-注册即用-17150f?style=flat-square)](https://www.bjxhbt.com/zhishu/word-demo/)
[![License: MIT](https://img.shields.io/badge/License-MIT-17150f?style=flat-square)](LICENSE)

核心是一支自研的分页排版引擎，排版精度达到**公文级**——页眉页脚、页码方案、
多级编号、版记落款这类严苛版式都能精确落纸，这是它与一般"富文本框"编辑器的
本质区别。公文只是这套能力的试金石：企业报告、合同协议、技术方案、正式函件，
同样受益于"写出来就能直接打印归档"的排版确定性。

- 官网：<https://www.bjxhbt.com/zhishu/word> ｜ 在线体验：<https://www.bjxhbt.com/zhishu/word-demo/>
- 许可证：[MIT](LICENSE) ｜ 商业支持：信恒博通（XinHengBoTong）

---

## 功能特性

| 能力 | 说明 |
| --- | --- |
| 文档编辑器 | **公文级排版精度**的自研分页内核：页眉页脚/首页奇偶页码、多级编号（一、（一）、1.、（1））、格式刷、正则查找替换、批注修订与送审流、版本管理——满足红头文件级的版式要求，亦完全适用于日常文档 |
| 表格编辑器 | .xlsx 单人编辑（Univer 内核）：新建/导入/编辑/保存/导出 |
| 文件导入导出 | docx 导入（样式/修订/超链接保真）、docx / pdf / html / xlsx 导出、大文件限流与转换报告知情降级 |
| AI 辅助 | 文档起草、续写、改写、摘要、全文校对——OpenAI 兼容接口接入，支持本地模型（如 Ollama），密钥仅存服务端 |
| 底座 | 本地账号 + RBAC 权限、部门、租户数据隔离、操作留痕、排版模板管理 |

**企业版模块**（社区版不含，[联系我们](#商业版)）：多人协同编辑、知识库与全文检索、
查重、API 嵌入对接、外部认证中心对接（SSO / IAM / 协同办公）、业务系统对接、
OFD（GB/T 33190 政务版式）导出。

## 技术栈

前端 Vue 3 + Tiptap（自研分页排版内核）+ Univer（表格）+ Element Plus；
后端 FastAPI + SQLAlchemy（PostgreSQL）；AI 经 OpenAI 兼容接口接入。

## 快速开始（Docker）

前提：Docker 20+ 与 Docker Compose v2。

```bash
# 1. 获取代码并配置后端环境
git clone https://github.com/bjxhbt/xh-knowledge-hub.git
cd xh-knowledge-hub
cp backend/.env.example backend/.env
#   编辑 backend/.env：把 JWT_SECRET 换成强随机串（必须，占位值会被启动预检拦截）
#   数据库口令不在此文件改：compose 会覆盖 .env 同名项，请到 docker/docker-compose.community.yml
#   同步修改 POSTGRES_PASSWORD 与 backend 的 DATABASE_URL 两处
#   生成强随机密钥：python -c "import secrets;print(secrets.token_hex(32))"

# 2. 构建并启动（PostgreSQL + 后端 + 前端站点）
docker compose -f docker/docker-compose.community.yml up -d --build

# 3. 创建管理员（等 backend 容器健康后执行）
docker compose -f docker/docker-compose.community.yml exec backend python scripts/create_admin.py

# 4. 浏览器访问
#    http://localhost:8080
```

默认端口：前端 `8080`、后端 API `8000`（可在 compose 中调整）。

## 首次登录

用 `create_admin` 生成的账号登录，系统会强制修改初始密码。进入
**AI 配置** 页填入模型服务（如本地 Ollama `http://host.docker.internal:11434/v1` 或任意
OpenAI 兼容端点）即可启用智能写作与校对；未配置模型时基础编辑不受影响。

## 「公文级」排版是什么意思

大多数 Web 编辑器输出的是"大概齐"的 HTML 流式排版；本项目的编辑内核按**固定纸面**
建模——分页、页眉页脚、页码、节与分栏都所见即所得，导出 DOCX/PDF 与编辑器内版式一致：

- 公文场景：红头、标题小标宋、正文仿宋、成文日期与版记的位置规则可直接套用排版模板；
- 通用场景：合同条款编号、报告页码、页眉 Logo、修订留痕，同样精确可控。

排版模板可在系统内管理，导出 Word 后版式仍然保持。

## 公文字体（可选增强）

因商业字体授权限制，源码包**不含**仿宋_GB2312、楷体_GB2312、黑体、长城小标宋等
政务场景常用字体。未提供字体时编辑器回退系统字体，功能不受影响；需要上述字形时，
将已获部署使用授权的字体文件放入 `frontend/src/assets/fonts/` 并恢复
`frontend/src/utils/fontAssets.ts` 的静态导入（写法见该文件注释），重新构建即可。
详见 [frontend/public/fonts/README.md](frontend/public/fonts/README.md)。

## 本地开发

```bash
# 后端（需本机 PostgreSQL 15；可单独起容器：
#   docker compose -f docker/docker-compose.community.yml up -d postgres）
cd backend
uv sync                                   # 安装依赖（社区版依赖集，不含 OFD 组）
cp .env.example .env                      # DATABASE_URL 指向本机库，ENVIRONMENT=community
uv run uvicorn app.main:app --port 48078  # 启动后端（首次启动自动建表与角色初始化）
uv run python scripts/create_admin.py     # 创建管理员

# 前端
cd frontend
npm ci
npm run dev                               # Vite 开发服务器，/api 已代理到本机 48078
```

社区版固定模块组合 `editor,ai`（构建期裁除，见 `frontend/.env.community` 与后端
`ENABLED_MODULES`）。企业模块的源码不在社区包内，请勿手工开启。

## 目录结构

```
├── frontend/            # Vue 3 前端（编辑器/表格/管理台）
│   └── src/components/editor/   # 自研分页排版内核
├── backend/
│   ├── app/api/v1/      # REST 路由（documents / ai / auth …）
│   ├── app/services/    # 业务服务（导入导出/版本/权限/打印 PDF）
│   └── scripts/         # create_admin.py 等运维脚本
├── docker/              # 社区版编排与 nginx 配置
└── docs/                # 部署手册与对接文档（随版本完善）
```

## 常见问题

- **启动报「JWT_SECRET 为空或仍为默认占位值」**：编辑 `backend/.env` 换成强随机串后重启。
- **忘记管理员密码**：连接数据库删除该用户行后重跑 `scripts/create_admin.py`（脚本幂等，同名跳过）。
- **8080 / 8000 端口被占用**：在 `docker/docker-compose.community.yml` 的 `ports` 中调整映射。
- **AI 调用失败**：在 AI 配置页检查服务地址（填到版本号为止，勿含 `/chat/completions`）与密钥；
  本地模型注意容器网络可达性（Ollama 用 `host.docker.internal`）。

## 商业版

信恒博通提供企业版与配套服务：多人协同、知识库与全文检索、API 嵌入对接、外部认证集成、
OFD 版式文件导出、内网部署实施、数据迁移、年度维护与定制开发。
企业版不改动社区代码的 MIT 许可，未采购服务亦可自行部署与二次开发社区版。

## 参与贡献

欢迎 Issue 与 PR：功能缺陷请附复现步骤与环境信息；安全漏洞请勿公开提交，
见 [SECURITY.md](SECURITY.md)（随版本完善）。

## License

[MIT](LICENSE) © 2026 信恒博通（XinHengBoTong）。第三方组件许可见 [backend/THIRD_PARTY/ATTRIBUTIONS.md](backend/THIRD_PARTY/ATTRIBUTIONS.md)。
