"""
汇率模块 exchange.py
====================
- 底层基准货币：CNY（飞书源 + BP v0.3 全是人民币口径）
- 展示货币：USD（默认）/ CNY / IDR / PHP / MYR / VND / SGD
- 月初汇率：主源 frankfurter 历史 /{YYYY-MM}-01（ECB 权威），VND 用 open.er-api 补
- 每月自动刷新：按月缓存到 data/rates.json，跨月自动重新拉取
- 离线/失败：回退到 hardcoded（2026-06 月初真实值）

不依赖 streamlit，可独立运行测试：
    .venv/bin/python exchange.py
"""
import json
import datetime
from pathlib import Path

try:
    import requests
except ImportError:
    requests = None

CACHE_PATH = Path(__file__).parent / "data" / "rates.json"
CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)

# 展示货币元数据（symbol / 中文名 / 紧凑单位风格）
CURRENCIES = {
    "USD": {"symbol": "$",   "name": "美元",         "style": "intl"},
    "CNY": {"symbol": "¥",   "name": "人民币",       "style": "cn"},
    "IDR": {"symbol": "Rp",  "name": "印尼盾",       "style": "intl"},
    "PHP": {"symbol": "₱",   "name": "菲律宾比索",   "style": "intl"},
    "MYR": {"symbol": "RM",  "name": "马来西亚林吉特", "style": "intl"},
    "VND": {"symbol": "₫",   "name": "越南盾",       "style": "intl"},
    "SGD": {"symbol": "S$",  "name": "新加坡元",     "style": "intl"},
}
CURRENCY_ORDER = ["USD", "CNY", "IDR", "PHP", "MYR", "VND", "SGD"]

# 2026-06-01 月初真实值（frankfurter 月初 + VND 用 er-api），base = USD（1 USD = X 货币）
FALLBACK_RATES = {
    "USD": 1.0,
    "CNY": 6.7651,
    "IDR": 17835.0,
    "PHP": 61.752,
    "MYR": 3.965,
    "VND": 26173.87,
    "SGD": 1.2778,
}

FRANKFURTER_SYMS = "CNY,IDR,PHP,MYR,SGD"  # frankfurter 不支持 VND
ALL_SYMS = ["CNY", "IDR", "PHP", "MYR", "VND", "SGD"]


def _month_str(today=None):
    today = today or datetime.date.today()
    return today.strftime("%Y-%m")


def _fetch_online(month_str):
    """拉取指定月份月初汇率（base=USD）。返回 (rates_dict, source_str)。"""
    if requests is None:
        return None, "no-requests"
    date = f"{month_str}-01"
    rates = {"USD": 1.0}
    source_parts = []

    # 1) 主源：frankfurter 历史月初（ECB，精确月初，权威）
    try:
        r = requests.get(
            f"https://api.frankfurter.dev/v1/{date}",
            params={"base": "USD", "symbols": FRANKFURTER_SYMS},
            timeout=10,
        )
        data = r.json()
        for k, v in data.get("rates", {}).items():
            rates[k] = float(v)
        if data.get("rates"):
            source_parts.append(f"frankfurter@{data.get('date', date)}")
    except Exception:
        pass

    # 2) 补 VND（frankfurter 无）及任何缺失币种：open.er-api latest
    need_supplement = [c for c in ALL_SYMS if c not in rates]
    if need_supplement:
        try:
            r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=10)
            er = r.json().get("rates", {})
            for c in need_supplement:
                if c in er:
                    rates[c] = float(er[c])
            source_parts.append("er-api(latest)")
        except Exception:
            pass

    # 3) hardcoded 补齐任何仍缺失的
    filled_fallback = False
    for c, v in FALLBACK_RATES.items():
        if c not in rates:
            rates[c] = v
            filled_fallback = True
    if filled_fallback:
        source_parts.append("fallback")

    if len(source_parts) == 0 or source_parts == ["fallback"]:
        return None, "offline"
    return rates, " + ".join(source_parts)


def get_rates(force_refresh=False, today=None):
    """
    返回 {month, rates, source, fetched_at}。
    - 本月已缓存 → 直接读缓存（不联网）
    - 跨月 / 强制 → 重新拉取并写缓存（实现"每月自动刷新"）
    - 拉取失败 → 旧缓存或 hardcoded fallback
    """
    cur_month = _month_str(today)

    # 读缓存
    cache = None
    if CACHE_PATH.exists():
        try:
            cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            cache = None

    if (not force_refresh) and cache and cache.get("month") == cur_month:
        return cache  # 本月已有，命中缓存

    # 本月首次（或跨月）→ 刷新
    rates, source = _fetch_online(cur_month)
    if rates is None:
        if cache and cache.get("rates"):
            # 联网失败，沿用上月缓存但标注
            cache["source"] = cache.get("source", "?") + " (stale, refresh failed)"
            return cache
        # 彻底离线 → hardcoded
        result = {
            "month": cur_month,
            "rates": dict(FALLBACK_RATES),
            "source": "hardcoded fallback (2026-06)",
            "fetched_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        _save_cache(result)
        return result

    result = {
        "month": cur_month,
        "rates": rates,
        "source": source,
        "fetched_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    _save_cache(result)
    return result


def _save_cache(result):
    try:
        CACHE_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def convert(value_cny, currency, rates):
    """把 CNY 基准值换算到目标币种。rates 是 base=USD 的 dict。"""
    if currency == "CNY":
        return value_cny
    r_cny = rates.get("CNY", FALLBACK_RATES["CNY"])
    r_tgt = rates.get(currency, FALLBACK_RATES.get(currency, 1.0))
    return value_cny * r_tgt / r_cny


def fmt_money(value_cny, currency, rates, decimals=None):
    """换算 + 紧凑格式化。CNY 用 万/亿；其它用 K/M/B。"""
    v = convert(value_cny, currency, rates)
    sym = CURRENCIES.get(currency, {}).get("symbol", "")
    a_abs = abs(v)
    sign = "-" if v < 0 else ""

    # 金额统一保留 1 位小数
    if currency == "CNY":
        if a_abs >= 1e8:
            return f"{sign}{sym}{a_abs/1e8:.1f}亿"
        if a_abs >= 1e4:
            return f"{sign}{sym}{a_abs/1e4:.1f}万"
        return f"{sign}{sym}{a_abs:,.1f}"
    else:
        if a_abs >= 1e9:
            return f"{sign}{sym}{a_abs/1e9:.1f}B"
        if a_abs >= 1e6:
            return f"{sign}{sym}{a_abs/1e6:.1f}M"
        if a_abs >= 1e3:
            return f"{sign}{sym}{a_abs/1e3:.1f}K"
        return f"{sign}{sym}{a_abs:,.1f}"


def rate_caption(currency, meta):
    """生成一行汇率说明文字。"""
    rates = meta["rates"]
    if currency == "CNY":
        return f"基准货币 = CNY · 汇率月份 {meta['month']}"
    r_cny = rates.get("CNY", FALLBACK_RATES["CNY"])
    r_tgt = rates.get(currency, 1.0)
    # 1 currency = ? CNY
    per_unit_cny = r_cny / r_tgt
    name = CURRENCIES.get(currency, {}).get("name", currency)
    return (f"展示货币 = {currency}（{name}）· "
            f"1 {currency} = ¥{per_unit_cny:.4f} · "
            f"汇率 {meta['month']} 月初 · 来源 {meta['source']}")


if __name__ == "__main__":
    print("=== 测试 get_rates() ===")
    m = get_rates()
    print(f"month={m['month']}  source={m['source']}  fetched={m['fetched_at']}")
    for c in CURRENCY_ORDER:
        print(f"  1 USD = {m['rates'].get(c):>12.4f} {c}")
    print("\n=== 测试 fmt_money（底层 ¥12,000 启动投入 / ¥144,000 月收入 / ¥-202,920 月净）===")
    for c in CURRENCY_ORDER:
        print(f"  {c:>4}: 启动 {fmt_money(12000, c, m['rates']):>14} | "
              f"月收入 {fmt_money(144000, c, m['rates']):>14} | "
              f"月净 {fmt_money(-202920, c, m['rates']):>14}")
    print("\n=== rate_caption ===")
    for c in ["USD", "CNY", "IDR", "VND"]:
        print(f"  {rate_caption(c, m)}")
