"""月龄/年龄计算：所有前端展示的"N个月M天"都从这里出，保证口径一致。"""
import calendar
from datetime import date, datetime


def age_parts(birth: date, at: date) -> tuple[int, int, int] | None:
    """返回 (岁, 月, 天)；at 早于出生日期时返回 None。"""
    if at < birth:
        return None

    y = at.year - birth.year
    m = at.month - birth.month
    d = at.day - birth.day

    if d < 0:
        m -= 1
        # 借上个月的天数
        prev_year, prev_month = (at.year, at.month - 1) if at.month > 1 else (at.year - 1, 12)
        d += calendar.monthrange(prev_year, prev_month)[1]

    if m < 0:
        y -= 1
        m += 12

    return y, m, d


def age_text(birth: date | None, at: datetime | date) -> str:
    """照片/记录的时刻月龄，如"3个月12天"；未出生或未设置生日返回空串。"""
    if birth is None:
        return ""
    at_date = at.date() if isinstance(at, datetime) else at
    parts = age_parts(birth, at_date)
    if parts is None:
        return ""
    y, m, d = parts
    return format_parts(y, m, d)


def baby_now_text(birth: date | None) -> str:
    """宝宝档案页展示的"现在"描述；支持未出生（预产期倒计时）。"""
    if birth is None:
        return "还没设置出生日期"
    today = date.today()
    parts = age_parts(birth, today)
    if parts is None:
        days = (birth - today).days
        return f"预产期还有{days}天，期待中…" if days else "预产期就是今天！"
    return "现在 " + format_parts(*parts)


def format_parts(y: int, m: int, d: int) -> str:
    if y == 0 and m == 0:
        return f"{d}天"
    if y == 0:
        return f"{m}个月{d}天" if d else f"{m}个月"
    text = f"{y}岁"
    if m:
        text += f"{m}个月"
    return text


WEEKDAY_NAMES = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]


def weekday_text(d: date) -> str:
    return WEEKDAY_NAMES[d.weekday()]
