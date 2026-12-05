# AzanLink for Home Assistant

Your [AzanLink](https://azanlink.live) azan times, reminders and Quran/adhkar schedules in Home Assistant —
as sensors and events for your own automations, and (if you like) the azan played on your own speakers.

It uses the same settings as AzanLink on Alexa and the Android app: your city or masjid (with its Jumu'ah
time), each prayer's ± minutes, dua after the azan, and your schedules (e.g. Surah Ya-Sin → Ar-Rahman after Fajr).

## Install

**With HACS (recommended)**

1. HACS → ⋮ (top right) → **Custom repositories**
2. Repository: `https://github.com/Muhammadusamataj/azanlink-homeassistant`, type **Integration** → Add
3. Find **AzanLink** in HACS → **Download** → restart Home Assistant

**By hand:** copy `custom_components/azanlink` into your Home Assistant `config/custom_components/` and restart.

## Connect

1. On [azanlink.live/account](https://azanlink.live/account) sign in (Google or Amazon), choose your city or
   masjid, then open **Android & Nest** → **Connect a phone**. You get a 6-character code.
2. Home Assistant → Settings → Devices & services → **Add integration** → **AzanLink** → type the code.

Home Assistant now shows up on the website as a connected device. Removing the integration also disconnects it.

## What you get

| Entity | What it is |
|---|---|
| `sensor.azanlink_next_azan` | Time of the next azan (attributes: prayer, audio links) |
| `sensor.azanlink_next_event` | The next azan, reminder or schedule |
| `sensor.azanlink_fajr` … `sensor.azanlink_isha` | Today's azan time for each prayer (your adjustments included) |
| `binary_sensor.azanlink_azan_playing` | On for 4 minutes from the start of each azan |

**Event `azanlink_event`** fires at every azan, reminder and schedule, with:
`type` (azan / reminder / schedule), `prayer`, `title`, `speech` (reminders) and `audio` (list of `{url, title}`).

## Play the azan on your speakers

Settings → Devices & services → AzanLink → **Configure**:

- **Speakers** — any `media_player` (Sonos, Google/Chromecast, Alexa Media Player, DLNA…). Several at once.
- **Volume during the azan** — the speaker goes to this volume and back to its own volume afterwards (0 = don't change).
- **What to play** — the azan (with dua and before-azan surahs) and/or your Quran & adhkar schedules.

Leave Speakers empty to use only the sensors and events in your own automations.

## Automation ideas

Pause the TV for the azan:

```yaml
automation:
  - alias: Pause TV for the azan
    triggers:
      - trigger: event
        event_type: azanlink_event
        event_data: { type: azan }
    actions:
      - action: media_player.media_pause
        target: { entity_id: media_player.living_room_tv }
```

Soft lights for Fajr:

```yaml
automation:
  - alias: Fajr lights
    triggers:
      - trigger: event
        event_type: azanlink_event
        event_data: { type: azan, prayer: Fajr }
    actions:
      - action: light.turn_on
        target: { entity_id: light.hallway }
        data: { brightness_pct: 30 }
```

Speak reminders ("Isha azan is in 10 minutes") with any TTS:

```yaml
automation:
  - alias: AzanLink reminders
    triggers:
      - trigger: event
        event_type: azanlink_event
        event_data: { type: reminder }
    actions:
      - action: tts.speak
        target: { entity_id: tts.google_translate_en_com }
        data:
          media_player_entity_id: media_player.kitchen
          message: "{{ trigger.event.data.speech }}"
```

## Without internet

The integration keeps a week of times and events on disk and sets its timers from them, so the sensors and
`azanlink_event` keep working when the internet (or azanlink.live) is down, also after a restart — your lights,
TV pausing and other local automations still run at the right minute. Playing the azan on a speaker needs the
internet, because the speaker streams the recording from azanlink.live or mp3quran.net.

## Changes

Edit everything (city, masjid, voices, reminders, schedules) on [azanlink.live/account](https://azanlink.live/account);
Home Assistant picks it up within the hour, or at once with the integration's **Reload**.
