"""Constants for ha-entur-skyss."""

DOMAIN = "ha_entur_skyss"
CONF_STOP_ID = "stop_id"
CONF_STOP_NAME = "stop_name"
CONF_MAX_DEPARTURES = "max_departures"

DEFAULT_MAX_DEPARTURES = 5
SCAN_INTERVAL_SECONDS = 45  # Entur anbefaler ikke hyppigere enn dette
MAX_FAILED_UPDATES = 3  # Feil på rad før sensoren blir utilgjengelig

API_URL = "https://api.entur.io/journey-planner/v3/graphql"
GEOCODER_URL = "https://api.entur.io/geocoder/v1/autocomplete"
CLIENT_NAME = "privatperson-ha-entur-skyss"

# Entry type: departure board for one stop (original) or a trip from A to B.
# Entries created before trips existed have no type and are departure boards.
CONF_TYPE = "type"
TYPE_DEPARTURES = "departures"
TYPE_TRIP = "trip"

CONF_FROM_ID = "from_id"
CONF_FROM_NAME = "from_name"
CONF_TO_ID = "to_id"
CONF_TO_NAME = "to_name"
CONF_NAME = "name"
CONF_MAX_TRIPS = "max_trips"
CONF_TIGHT_MINUTES = "tight_minutes"
CONF_LONG_WAIT_MINUTES = "long_wait_minutes"
CONF_TICKET_MINUTES = "ticket_minutes"

DEFAULT_MAX_TRIPS = 5
DEFAULT_TIGHT_MINUTES = 5
DEFAULT_LONG_WAIT_MINUTES = 30
DEFAULT_TICKET_MINUTES = 0  # 0 = off
TRIP_SCAN_INTERVAL_SECONDS = 120  # trips change slowly; spare the API
