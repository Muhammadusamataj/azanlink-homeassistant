"""Constants for the AzanLink integration."""

DOMAIN = "azanlink"
API_BASE = "https://azanlink.live"

CONF_TOKEN = "token"
CONF_PLAYERS = "media_players"
CONF_VOLUME = "volume"
CONF_PLAY_TYPES = "play_types"

# What the integration plays by itself on the chosen speakers (reminders are spoken text, not audio).
PLAY_TYPES = ["azan", "schedule"]

# Event on the bus at every azan, reminder and schedule — for your own automations.
EVENT = "azanlink_event"

# How often the week-ahead plan is fetched again (it is also kept on disk for when the internet is down).
REFRESH_MINUTES = 60
# Alarms are set this far ahead; the next refresh sets the rest.
SCHEDULE_AHEAD_HOURS = 30
# "Azan playing" stays on this long after an azan starts.
AZAN_ON_MINUTES = 4
