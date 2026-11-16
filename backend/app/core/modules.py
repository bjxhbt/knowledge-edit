"""业务模块注册表（F3-B1）：显式模块表的唯一权威登记点。

此前 module_enabled 每次调用都现场拆分 settings.ENABLED_MODULES，散落
main / router / iam 多处；现由应用工厂（app/factory.py 的 create_app）经
set_enabled_modules 一次性登记，此后所有查询读登记态。未显式登记时惰性
回退到 settings 缺省（兼容 router 等模块级求值场景与既有部署）。
"""

from __future__ import annotations

_ENABLED: frozenset[str] | None = None


def _default_modules() -> frozenset[str]:
    from app.core.config import settings

    return frozenset(m.strip() for m in settings.ENABLED_MODULES.split(",") if m.strip())


def set_enabled_modules(modules: list[str] | None) -> None:
    """应用工厂装配时登记启用模块；None = 按 settings.ENABLED_MODULES 缺省。"""
    global _ENABLED
    _ENABLED = frozenset(modules) if modules is not None else _default_modules()


def _current() -> frozenset[str]:
    if _ENABLED is None:
        set_enabled_modules(None)
    assert _ENABLED is not None
    return _ENABLED


def module_enabled(name: str) -> bool:
    """判断业务模块是否启用。core 能力不在此开关控制，恒可用。"""
    return name in _current()


def enabled_modules() -> list[str]:
    """当前启用的模块清单（按名称排序，供诊断/健康检查）。"""
    return sorted(_current())
