"""启动预检：在数据库连接/迁移之前校验环境配置，fail-fast。

设计要点：
- 纯读 settings + os 检查，幂等无副作用（uvicorn --workers N 时每个 worker 各跑一次，必须可重复执行）。
- 错误信息只报告「缺哪个变量 / 哪条规则不满足」，绝不回显变量值（密钥安全）。
- 规则对应 docs/多环境配置管理规范.md 第 7 节。
- 生产容器经 compose 注入进程环境（优先级最高），本预检对 production/prod2 的要求与 compose 的
  `${VAR:?}` 必填表达式一致，二者互为兜底；直接 uvicorn 启动（绕过 compose）时由预检把住底线。
"""

import os

from app.core.config import VALID_ENVIRONMENTS, module_enabled, settings as default_settings

# 视为「不安全默认值」的 JWT 密钥（空串或明显占位）—— test / 生产环境禁止使用
_INSECURE_JWT_SECRETS = {
    "",
    "ai-gov-assistant-jwt-secret-change-in-production",
    "change-me-to-a-secure-random-string",
    "change-me-to-a-strong-random-value",
    "secret",
    "changeme",
}


class PreflightError(RuntimeError):
    """预检失败：聚合所有不满足的规则，一次性报告。"""


def _add(problems: list[str], condition: bool, message: str) -> None:
    if not condition:
        problems.append(message)


def _require(problems: list[str], env: str, name: str, current_settings) -> None:
    value = getattr(current_settings, name, "") or ""
    if not str(value).strip():
        problems.append(f"[{env}] 缺少必填配置：{name}")


def _check_dir(problems: list[str], name: str, current_settings) -> None:
    path = str(getattr(current_settings, name, "") or "").strip()
    if not path:
        problems.append(f"缺少存储目录配置：{name}")
        return
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        problems.append(f"存储目录无法创建：{name}={path}")
        return
    if not os.access(path, os.W_OK):
        problems.append(f"存储目录不可写：{name}={path}")


def run_preflight(current_settings=None) -> None:
    """执行启动预检。失败时聚合所有问题抛 PreflightError；通过则静默返回。

    current_settings 省略时用模块级 settings；测试时可注入定制 Settings。
    """
    s = current_settings if current_settings is not None else default_settings

    problems: list[str] = []

    env = os.getenv("ENVIRONMENT", "development")
    _add(
        problems,
        env in VALID_ENVIRONMENTS,
        f"ENVIRONMENT='{env}' 非法，合法值：{sorted(VALID_ENVIRONMENTS)}",
    )

    # 1. JWT：community（社区自部署）与 test / 生产 禁止空或默认占位
    if env in {"community", "test", "production", "production2", "xhbt1"}:
        jwt = str(getattr(s, "JWT_SECRET", "") or "")
        _add(
            problems,
            jwt.strip() not in _INSECURE_JWT_SECRETS,
            f"[{env}] JWT_SECRET 为空或仍为默认占位值（请生成强随机串）",
        )

    # y-websocket 权限撤销轮询的内网共享密钥。没有它，已建立连接无法在
    # 分享权限变化后及时断开，生产/测试环境均不允许静默降级。
    # 仅启用协同模块时要求（去协同时不部署 y-websocket，无需此密钥）。
    if env in {"test", "production", "production2", "xhbt1"} and module_enabled("collab"):
        _require(problems, env, "COLLAB_INTERNAL_SECRET", s)

    # 2. DEBUG：生产强制关闭
    if env in {"production", "production2", "xhbt1"}:
        _add(
            problems,
            getattr(s, "DEBUG", True) is False,
            f"[{env}] DEBUG 必须为 False",
        )

    # 3. SSO 全套：production 必填
    if env == "production":
        for name in ("SSO_AUTH_BASE", "SSO_API_BASE", "SSO_CLIENT_ID", "SSO_CLIENT_SECRET", "SSO_SM2_PUBLIC_KEY"):
            _require(problems, env, name, s)

    # 4. COS：production2 / development2 必填
    if env in {"production2", "development2"}:
        _require(problems, env, "COS_API_BASE", s)

    # 5. 认证中心（xhbt1）：OAuth2 对接全套必填
    if env == "xhbt1":
        for name in ("AUTH_CENTER_BASE", "OAUTH2_CLIENT_ID", "OAUTH2_CLIENT_SECRET", "OAUTH2_REDIRECT_URI"):
            _require(problems, env, name, s)

    # 5. 存储目录可写（UPLOAD_DIR / FILE_BASE_DIR）
    _check_dir(problems, "UPLOAD_DIR", s)
    _check_dir(problems, "FILE_BASE_DIR", s)

    if problems:
        raise PreflightError("启动配置预检失败：\n  - " + "\n  - ".join(problems))
