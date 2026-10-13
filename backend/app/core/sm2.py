"""
SM2 国密加密工具

主平台部分接口（部门树 / 部门下用户）要求 orgNo / clientId / clientSecret
以 SM2 加密后上送。SM2 为非对称加密，使用主平台下发的 SM2 公钥加密，
主平台侧用对应私钥解密。

公钥由 settings.SSO_SM2_PUBLIC_KEY 提供，支持两种 hex 格式：
- X.509 SubjectPublicKeyInfo DER（带算法 OID 头）：自动提取尾部 04 开头的裸公钥
- 裸公钥（04 + X + Y，共 130 位 hex）：直接使用

默认输出 C1C3C2（GM/T 0003 新标准）、带 04 前缀、hex 编码。
若主平台返回 905（参数解密失败），按下方常量切换模式 / 前缀 / 编码后重试。
"""
from __future__ import annotations

from app.core.config import settings

# ── 联调可调：主平台 SM2 解密参数（默认国标 C1C3C2 + 带04前缀 + hex）──
SM2_MODE = "C1C3C2"  # "C1C3C2" | "C1C2C3"
SM2_WITH_PREFIX = True  # 是否带 04 前缀
SM2_OUTPUT = "hex"  # "hex" | "base64"


def _bare_public_key(public_key_hex: str) -> str:
    """从 SPKI DER 或裸公钥 hex 中取出 04 开头的裸公钥（130 位 hex）。

    主平台下发的公钥通常是 X.509 SubjectPublicKeyInfo DER（带 SM2 算法 OID 头），
    gmssl 需要的是 04 开头的裸公钥。裸公钥固定 130 位（04 + X32 + Y32）。
    """
    pk = public_key_hex.strip().replace(" ", "").replace("\n", "")
    if len(pk) >= 130:
        bare = pk[-130:]
        if bare[:2].lower() == "04":
            return bare.lower()
    raise ValueError(
        "SM2 公钥格式无法识别，期望含 04 开头的 130 位裸公钥，"
        f"实际长度 {len(pk)}"
    )


def sm2_encrypt(plaintext: str) -> str:
    """用主平台 SM2 公钥加密明文，返回约定的密文串（默认 hex）。

    gmssl 3.2.2 的 encrypt 输出为 C1(64=X32+Y32, 不带04) + C3(32) + C2(明文等长)，
    据此按 SM2_MODE 重排、按 SM2_WITH_PREFIX 决定是否补未压缩点前缀 04。
    """
    from gmssl import sm2  # 延迟导入：未安装 gmssl 时不影响其它功能启动

    if not settings.SSO_SM2_PUBLIC_KEY:
        raise ValueError("未配置 SSO_SM2_PUBLIC_KEY，无法进行 SM2 加密")

    public_key = _bare_public_key(settings.SSO_SM2_PUBLIC_KEY)
    # gmssl 实际默认 mode=0 输出 C1C2C3（其 docstring 误写为 1）；显式 mode=1 让其输出 C1C3C2
    crypt = sm2.CryptSM2(public_key=public_key, private_key="", mode=1)
    cipher = crypt.encrypt(plaintext.encode("utf-8"))
    c1, c3, c2 = cipher[0:64], cipher[64:96], cipher[96:]
    ordered = (c1 + c2 + c3) if SM2_MODE == "C1C2C3" else (c1 + c3 + c2)
    if SM2_WITH_PREFIX:
        ordered = b"\x04" + ordered  # 补未压缩点前缀（国标 SM2 密文通常带 04）
    if SM2_OUTPUT == "base64":
        import base64

        return base64.b64encode(ordered).decode("ascii")
    return ordered.hex()
