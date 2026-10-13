"""分块策略包：每个策略实现统一接口 chunk_document(text, **opts) -> list[str]。

策略不直接读配置：尺寸参数由 registry 统一注入（CHUNK_TARGET_CHARS /
CHUNK_MAX_CHARS / CHUNK_OVERLAP_CHARS），便于预览接口按相同参数实时复算。
"""
