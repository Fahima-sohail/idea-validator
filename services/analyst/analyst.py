from __future__ import annotations

import hashlib
import os
import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import create_engine, delete, func, select, update
from sqlalchemy.orm import Session

from libs.schemas import NicheGapRecord, NicheRecord, NicheTrendRecord
from services.kb.models import Card, CardSource, Niche, NicheStat


def _key(label: str) -> str:
    return re.sub(r"\s+", " ", label.casefold()).strip()


def load_config(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as stream:
        value = yaml.safe_load(stream) or {}
    trend = value.get("trend", {})
    gaps = value.get("gaps", {})
    if not 0 <= float(trend.get("rising_growth_min", -1)):
        raise ValueError("rising_growth_min must be non-negative")
    if int(trend.get("saturated_launches_min", 0)) < 1:
        raise ValueError("saturated_launches_min must be positive")
    if int(gaps.get("complaint_card_min", 0)) < 1 or int(gaps.get("few_products_max", -1)) < 0:
        raise ValueError("gap thresholds are invalid")
    return value


class NicheAnalyst:
    """Cluster by card-owned niche labels and persist month aggregates."""

    def __init__(self, database_url: str, config: dict[str, Any]):
        self.engine = create_engine(database_url)
        self.config = config

    def ping(self) -> None:
        with self.engine.connect() as connection:
            connection.execute(select(1))
            connection.execute(select(func.count(Card.id)))

    def refresh(self) -> dict[str, Any]:
        with Session(self.engine) as db:
            cards = db.execute(select(Card, CardSource.platform).outerjoin(CardSource, CardSource.card_id == Card.id)).all()
            total = db.scalar(select(func.count(Card.id))) or 0
            missing_dates = db.scalar(select(func.count(Card.id)).where(Card.published_at.is_(None))) or 0

            groups: dict[str, dict[str, Any]] = {}
            for card, source in cards:
                label = (card.niche or "").strip()
                if not label:
                    continue
                source = source or ""
                key = _key(label)
                group = groups.setdefault(key, {"name": label, "cards": [], "months": defaultdict(lambda: {"launches": 0, "mentions": 0})})
                group["cards"].append((card, source))
                if card.published_at:
                    month = card.published_at.strftime("%Y-%m")
                    stats = group["months"][month]
                    text = f"{card.name} {card.full_text}".casefold()
                    mentions = text.count(label.casefold())
                    stats["mentions"] += max(1, mentions)  # an explicit niche tag counts as one mention
                    if card.stage.casefold() == "launched" or source.casefold() in self.config["gaps"]["product_sources"]:
                        stats["launches"] += 1

            db.execute(update(Card).values(niche_id=None))
            db.flush()
            db.execute(delete(NicheStat))
            db.execute(delete(Niche))
            response_niches: list[NicheRecord] = []
            response_trends: list[NicheTrendRecord] = []
            response_gaps: list[NicheGapRecord] = []
            card_niche_links: list[tuple[Card, str]] = []
            for key, group in sorted(groups.items()):
                month_values = group["months"]
                month_keys = sorted(month_values)
                if month_keys:
                    start = date.fromisoformat(month_keys[0] + "-01")
                    end = date.fromisoformat(month_keys[-1] + "-01")
                    cursor = start
                    while cursor <= end:
                        month_values.setdefault(cursor.strftime("%Y-%m"), {"launches": 0, "mentions": 0})
                        cursor = date(cursor.year + (cursor.month == 12), (cursor.month % 12) + 1, 1)
                monthly = [{"month": month, **values} for month, values in sorted(month_values.items())]
                launches = [item["launches"] for item in monthly]
                trend, slope = self._trend(launches)
                niche_id = "niche_" + hashlib.sha256(key.encode()).hexdigest()[:20]
                db.add(Niche(id=niche_id, name=group["name"], size=len(group["cards"]), trend_slope=slope))
                for card, _source in group["cards"]:
                    card_niche_links.append((card, niche_id))
                for item in monthly:
                    db.add(NicheStat(niche_id=niche_id, month=item["month"], launches=item["launches"], mentions=item["mentions"]))
                response_niches.append(NicheRecord(name=group["name"], size=len(group["cards"]), trend=trend))
                response_trends.append(NicheTrendRecord(name=group["name"], trend=trend, monthly=monthly))
                gaps = self.config["gaps"]
                complaint_cards = []
                product_count = 0
                for card, source in group["cards"]:
                    text = f"{card.name} {card.full_text}".casefold()
                    if any(str(term).casefold() in text for term in gaps["complaint_terms"]):
                        complaint_cards.append(card.id)
                    if card.stage.casefold() == "launched" or source.casefold() in gaps["product_sources"]:
                        product_count += 1
                if (len(complaint_cards) >= int(gaps["complaint_card_min"])
                        and product_count <= int(gaps["few_products_max"])):
                    response_gaps.append(NicheGapRecord(name=group["name"], complaint_cards=len(complaint_cards),
                                                        product_count=product_count, evidence_card_ids=sorted(complaint_cards)))
            # PostgreSQL otherwise may flush Card FK updates before inserting the
            # corresponding Niche rows because these models have no ORM relationship.
            db.flush()
            for card, niche_id in card_niche_links:
                card.niche_id = niche_id
            db.commit()
        self._latest = {"niches": response_niches, "trends": response_trends, "gaps": response_gaps,
                        "coverage": {"cards": int(total), "missing_published_at": int(missing_dates),
                                     "missing_published_at_share": float(missing_dates / total) if total else 0.0}}
        return self._latest

    def _trend(self, launches: list[int]) -> tuple[str, float]:
        cfg = self.config["trend"]
        if len(launches) < 2:
            return "flat", 0.0
        previous, latest = launches[-2], launches[-1]
        growth = (latest - previous) / max(previous, 1)
        if growth >= float(cfg["rising_growth_min"]):
            return "rising", growth
        if sum(launches) >= int(cfg["saturated_launches_min"]) and growth <= float(cfg["saturated_growth_max"]):
            return "saturated", growth
        return "flat", growth

    def result(self) -> dict[str, Any]:
        if not hasattr(self, "_latest"):
            return self.refresh()
        return self._latest
