from __future__ import annotations
from datetime import datetime, timezone


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def row(r) -> dict:
    return dict(r) if r is not None else {}


def rows(rs) -> list[dict]:
    return [dict(x) for x in rs]


# 规钉页「拉回收口」拨位的两档 canonical 值。
# 注意：这与 policy.void_on_reconnect（种子旧格「重连作废」，是/否）是两回事，
# 拉回裁决只认 reconnect_closure 这一个拨位，TTL / 自动投递 / 旧格都不能替代。
CLOSURE_VOID = "拉回作废"
CLOSURE_CONTINUE = "拉回续待"


def normalize_closure(value) -> str:
    """把各种写法的拨位输入归一到两档 canonical 值；无法识别时按「拉回续待」处理。"""
    if value is None:
        return CLOSURE_CONTINUE
    v = str(value).strip()
    if not v:
        return CLOSURE_CONTINUE
    low = v.lower()
    if "废" in v or low in {
        "void",
        "voided",
        "void_on_reconnect",
        "cancel",
        "discard",
        "false",
        "0",
        "off",
    }:
        return CLOSURE_VOID
    if "续" in v or "留" in v or low in {
        "continue",
        "keep",
        "pending",
        "resume",
        "true",
        "1",
        "on",
    }:
        return CLOSURE_CONTINUE
    # 中文裸值「作废」已被上面的「废」覆盖；其余未知写法不擅自作废，按续待保守处理。
    return CLOSURE_CONTINUE
