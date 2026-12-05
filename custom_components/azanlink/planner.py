"""Reading an AzanLink plan, without Home Assistant (so it can be tested on its own).

The plan comes from GET https://azanlink.live/api/device/plan — the same one the Android app
uses: today's and the coming week's prayer times, and every azan, reminder and Quran/adhkar
schedule with its exact time (epoch ms) and the recordings to play.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

PRAYERS = ("Fajr", "Dhuhr", "Asr", "Maghrib", "Isha")


@dataclass(frozen=True)
class AudioItem:
    url: str
    title: str


@dataclass(frozen=True)
class PlanEvent:
    id: str
    at: datetime  # UTC
    type: str  # azan | reminder | schedule
    title: str
    prayer: str | None = None
    speech: str | None = None
    audio: tuple[AudioItem, ...] = field(default_factory=tuple)

    def playable(self) -> list[AudioItem]:
        """Recordings Home Assistant can stream (files kept only on a phone/TV are left out)."""
        return [a for a in self.audio if a.url.startswith("https://")]

    def as_event_data(self) -> dict:
        """What the azanlink_event carries on the event bus."""
        return {
            "id": self.id,
            "type": self.type,
            "prayer": self.prayer,
            "title": self.title,
            "speech": self.speech,
            "audio": [{"url": a.url, "title": a.title} for a in self.playable()],
        }


@dataclass(frozen=True)
class Plan:
    place: str | None
    timezone: str | None
    needs_setup: bool
    days: tuple[tuple[str, dict], ...]  # (date, {prayer: "HH:MM"})
    events: tuple[PlanEvent, ...]

    def upcoming(self, now: datetime, within_s: float | None = None) -> list[PlanEvent]:
        """Events after now (and before now + within_s), soonest first."""
        out = [e for e in self.events if e.at > now and (within_s is None or (e.at - now).total_seconds() <= within_s)]
        return sorted(out, key=lambda e: e.at)

    def next_of(self, now: datetime, kind: str) -> PlanEvent | None:
        return next((e for e in self.upcoming(now) if e.type == kind), None)

    def times_on(self, day: str) -> dict[str, datetime]:
        """A day's azan times (with the user's ± minutes / masjid times) as UTC datetimes.
        The plan's `days` keep the whole day, also the prayers that have already passed."""
        row = next((t for d, t in self.days if d == day), None)
        if not row:
            return {}
        try:
            zone = ZoneInfo(self.timezone or "UTC")
        except (KeyError, ValueError):
            zone = timezone.utc
        out: dict[str, datetime] = {}
        for prayer in PRAYERS:
            hhmm = row.get(prayer)
            try:
                h, m = (int(x) for x in str(hhmm).split(":")[:2])
                local = datetime.combine(date.fromisoformat(day), time(h, m), tzinfo=zone)
            except (TypeError, ValueError):
                continue
            out[prayer] = local.astimezone(timezone.utc)
        return out

    def today_times(self, now: datetime) -> dict[str, datetime]:
        """Today's times in the place's own time zone."""
        try:
            zone = ZoneInfo(self.timezone or "UTC")
        except (KeyError, ValueError):
            zone = timezone.utc
        return self.times_on(now.astimezone(zone).date().isoformat())


def _utc(ms: float) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


def parse_plan(data: dict) -> Plan:
    """The JSON from /api/device/plan → Plan. Unknown or broken entries are skipped."""
    events: list[PlanEvent] = []
    for raw in data.get("events") or []:
        try:
            audio = tuple(
                AudioItem(str(a["url"]), str(a.get("title") or "AzanLink"))
                for a in raw.get("audio") or []
                if a and a.get("url")
            )
            events.append(
                PlanEvent(
                    id=str(raw["id"]),
                    at=_utc(float(raw["at"])),
                    type=str(raw.get("type") or "azan"),
                    title=str(raw.get("title") or "AzanLink"),
                    prayer=raw.get("prayer") or None,
                    speech=raw.get("speech") or None,
                    audio=audio,
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    days = tuple(
        (str(d["date"]), {p: (d.get("times") or {}).get(p) for p in PRAYERS})
        for d in data.get("days") or []
        if d and d.get("date")
    )
    return Plan(
        place=data.get("place") or None,
        timezone=data.get("timezone") or None,
        needs_setup=bool(data.get("needsSetup")),
        days=days,
        events=tuple(sorted(events, key=lambda e: e.at)),
    )
