"""The plan reader works on the same JSON the website sends to the Android app."""
import importlib.util
import pathlib
import sys
from datetime import datetime, timezone

# Load planner.py on its own (no Home Assistant needed for these tests).
_path = pathlib.Path(__file__).parents[1] / "custom_components" / "azanlink" / "planner.py"
_spec = importlib.util.spec_from_file_location("planner", _path)
planner = importlib.util.module_from_spec(_spec)
sys.modules["planner"] = planner  # dataclasses look the module up while it loads
_spec.loader.exec_module(planner)

MS = lambda iso: datetime.fromisoformat(iso).timestamp() * 1000  # noqa: E731

PLAN = {
    "place": "Islamabad, Pakistan",
    "timezone": "Asia/Karachi",
    "days": [
        {"date": "2026-12-06", "times": {"Fajr": "05:30", "Dhuhr": "12:00", "Asr": "15:21", "Maghrib": "16:59", "Isha": "18:28"}},
        {"date": "2026-12-07", "times": {"Fajr": "05:31", "Dhuhr": "12:00", "Asr": "15:21", "Maghrib": "16:59", "Isha": "18:28"}},
    ],
    "events": [
        {"id": "2026-12-06|Isha|azan", "at": MS("2026-12-06T13:28:00+00:00"), "type": "azan", "prayer": "Isha",
         "title": "Isha azan", "audio": [{"url": "https://azanlink.live/audio/madina-azan.mp3", "title": "Isha azan"},
                                          {"url": "https://x/api/private-audio?f=dua.mp3&sig=1", "title": "Dua after azan"}]},
        {"id": "2026-12-06|Isha|reminder", "at": MS("2026-12-06T13:18:00+00:00"), "type": "reminder", "prayer": "Isha",
         "title": "Isha in 10 minutes", "speech": "Isha azan is in 10 minutes.", "audio": []},
        {"id": "2026-12-06|sched|S1", "at": MS("2026-12-06T13:58:00+00:00"), "type": "schedule", "title": "Surah Al-Mulk",
         "audio": [{"url": "https://cdn.mp3quran.net/audio/mishary-alafasy/r1/067.mp3", "title": "Surah Al-Mulk"},
                   {"url": "local:My recording.mp3", "title": "My recording"}]},
        {"id": "2026-12-06|Maghrib|azan", "at": MS("2026-12-06T11:59:00+00:00"), "type": "azan", "prayer": "Maghrib",
         "title": "Maghrib azan", "audio": []},
        {"id": "broken", "at": "not a time", "type": "azan"},
    ],
}


def test_parses_and_sorts_events():
    plan = planner.parse_plan(PLAN)
    assert plan.place == "Islamabad, Pakistan"
    assert [e.id for e in plan.events] == [
        "2026-12-06|Maghrib|azan", "2026-12-06|Isha|reminder", "2026-12-06|Isha|azan", "2026-12-06|sched|S1",
    ]  # the broken one is skipped
    assert plan.events[2].at == datetime(2026, 12, 6, 13, 28, tzinfo=timezone.utc)


def test_upcoming_and_next():
    plan = planner.parse_plan(PLAN)
    now = datetime(2026, 12, 6, 13, 0, tzinfo=timezone.utc)  # after Maghrib, before Isha
    assert [e.type for e in plan.upcoming(now)] == ["reminder", "azan", "schedule"]
    assert [e.type for e in plan.upcoming(now, within_s=20 * 60)] == ["reminder"]
    assert plan.next_of(now, "azan").prayer == "Isha"


def test_only_streamable_audio_and_event_data():
    plan = planner.parse_plan(PLAN)
    mulk = plan.events[3]
    assert [a.title for a in mulk.playable()] == ["Surah Al-Mulk"]  # local: files stay on phones/TVs
    data = plan.events[2].as_event_data()
    assert data["type"] == "azan" and data["prayer"] == "Isha"
    assert [a["title"] for a in data["audio"]] == ["Isha azan", "Dua after azan"]


def test_today_times_include_prayers_already_passed():
    plan = planner.parse_plan(PLAN)
    evening = datetime(2026, 12, 6, 14, 0, tzinfo=timezone.utc)  # 19:00 in Islamabad
    times = plan.today_times(evening)
    assert sorted(times) == ["Asr", "Dhuhr", "Fajr", "Isha", "Maghrib"]
    assert times["Fajr"] == datetime(2026, 12, 6, 0, 30, tzinfo=timezone.utc)  # 05:30 PKT
    # Just after midnight in Islamabad it is already the 7th there.
    assert plan.today_times(datetime(2026, 12, 6, 19, 30, tzinfo=timezone.utc))["Fajr"] == datetime(2026, 12, 7, 0, 31, tzinfo=timezone.utc)


def test_needs_setup_plan():
    plan = planner.parse_plan({"needsSetup": True, "events": [], "days": []})
    assert plan.needs_setup and not plan.events and plan.today_times(datetime.now(timezone.utc)) == {}
