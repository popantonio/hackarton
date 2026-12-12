"""Score only the validated responses belonging to a run."""

from collections import Counter, defaultdict
from statistics import median

from .contracts import Response, cents


def _percentage(numerator: int, denominator: int) -> float | None:
    return round(100 * numerator / denominator, 2) if denominator else None


def _metrics(expected: int, rows: list[Response], asking: int) -> dict:
    favorable = sum(row.support for row in rows)
    objections = Counter(row.objection for row in rows if row.objection is not None)
    prices = [cents(row.max_wtp_eur) for row in rows if row.max_wtp_eur is not None]
    at_price = sum(price >= asking for price in prices)
    return {
        "persona_count": expected,
        "support_count": len(rows),
        "favorable_count": favorable,
        "hype_pct": _percentage(favorable, len(rows)),
        "objections": [
            {"category": category, "count": count}
            for category, count in sorted(objections.items(), key=lambda item: (-item[1], item[0]))
        ],
        "price_count": len(prices),
        "median_wtp_eur": median(prices) / 100 if prices else None,
        "at_or_above_count": at_price,
        "at_or_above_pct": _percentage(at_price, len(prices)),
    }


def summarize(counts: dict[str, int], rows: list[Response], price_eur: int | float) -> dict:
    groups = defaultdict(list)
    for row in rows:
        groups[row.segment_id].append(row)
    asking = cents(price_eur)
    return {
        "simulated": True,
        "overall": _metrics(sum(counts.values()), rows, asking),
        "segments": [
            {"segment_id": key, **_metrics(size, groups[key], asking)}
            for key, size in counts.items()
        ],
    }
