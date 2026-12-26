# ha-entur-skyss

**See when the next bus leaves, right in Home Assistant.** Add the stops you use, and get one sensor per stop with line number, destination and minutes until departure — in real time from [Entur](https://entur.no). Works with bus, light rail, train, tram, metro and boat at any Norwegian stop.

![Next departures from a stop](custom_components/ha_entur_skyss/docs/dashboard_markdown_card.png)

> **🇳🇴 Norsk oppsummering:** Se når neste buss går, rett i Home Assistant. Legg inn holdeplassene du bruker, så får du én sensor per holdeplass med linjenummer, destinasjon og minutter til avgang — i sanntid fra [Entur](https://entur.no), oppdatert hvert 45. sekund. Fungerer for alle norske holdeplasser, f.eks. med [Skyss](https://www.skyss.no) i Vestland og [AtB](https://www.atb.no) i Trøndelag. Installeres via HACS og settes opp i brukergrensesnittet, uten YAML.
>
> **Kom i gang:** Finn holdeplassens ID på [stoppested.entur.org](https://stoppested.entur.org), gå til **Innstillinger → Enheter og tjenester → Legg til integrasjon → Entur Skyss**, velg **Avgangstavle for ett stoppested** og lim inn ID-en. Gjenta for hver holdeplass. Vil du ha en ferdig avgangstavle på nettbrett, finnes dashboardkortet [Entur Skyss Card](https://github.com/Trodah/entur-skyss-card).
>
> Trenger du mer, kan du også følge en [reise fra A til B](#trips-from-a-to-b) med bytter.

### Works with your bus company

| <img src="custom_components/ha_entur_skyss/docs/entur_skyss.png" alt="Skyss" width="80"> | <img src="custom_components/ha_entur_skyss/docs/atb.png" alt="AtB" width="80"> | 🚏 |
|:---:|:---:|:---:|
| **[Skyss](https://www.skyss.no)** | **[AtB](https://www.atb.no)** | **All the others** |
| Bergen and Vestland | Trondheim and Trøndelag | Any Norwegian stop in Entur |

Despite the name, the integration is not limited to Skyss. It was developed with Skyss in Bergen and is also used with AtB in Trøndelag.

### Quick start

1. [Install](#installation) the integration from HACS and restart Home Assistant
2. Find the ID of your stop at [stoppested.entur.org](https://stoppested.entur.org), e.g. `NSR:StopPlace:62356` ([more about IDs](#finding-your-stop-id))
3. Go to **Settings → Devices & Services → Add Integration → Entur Skyss**, choose **Departure board for one stop** and paste the ID
4. Repeat for every stop you want to follow
5. Show the departures on your [dashboard](#dashboard-cards)

The sensor's state is the number of minutes until the next departure. The list of upcoming departures is in the `departures` attribute.

### Features

- Next departures in real time, with line number, destination and minutes left
- As many stops as you need, one sensor for each
- A whole stop, or just one platform if you only want one direction
- 1–20 departures per stop
- Set up in the UI, no YAML needed. Name and number of departures can be changed later
- Updates every 45 seconds (as recommended by Entur)
- Optional: [trips from A to B](#trips-from-a-to-b) with changes, for journeys where one stop isn't enough

### Related integrations

#### Official HA Entur integration
HA has a [built-in Entur integration](https://www.home-assistant.io/integrations/entur_public_transport), but it is **Legacy** and requires `configuration.yaml`. This one uses a modern UI and is installable via HACS.

#### ha-entur_sx by DTekNO
This integration is **not** the same as [ha-entur_sx by DTekNO](https://github.com/DTekNO/ha-entur_sx). They serve different purposes:

| | ha-entur_sx (DTekNO) | ha-entur-skyss (this) |
|---|---|---|
| **What** | Alerts about cancellations and delays | Next departures from a stop |
| **API** | SIRI-SX (Situation Exchange) | Journey Planner GraphQL |
| **Use case** | "Is my bus cancelled?" | "When does the next bus leave?" |

All three work great together!

### Installation

#### HACS (recommended)
1. Open HACS in Home Assistant
2. Search for **Entur Skyss** under Integrations
3. Install and restart Home Assistant

#### Manual
1. Download this repository as a ZIP
2. Extract and copy the `custom_components/ha_entur_skyss/` folder to your HA `config/custom_components/` directory
3. Restart Home Assistant

### Configuration

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for **Entur Skyss**
3. Choose **Departure board for one stop**
4. Enter the ID of your stop or platform. Display name and number of departures are optional
5. Repeat for each stop you want to follow

Valid ID formats:

| Format | Example | Description |
|--------|---------|-------------|
| `NSR:StopPlace:XXXXX` | `NSR:StopPlace:62356` | Full stop — all departures from all platforms |
| `NSR:Quay:XXXXX` | `NSR:Quay:53118` | One specific platform (national ID) |
| `SKY:Quay:XXXXXXXX` | `SKY:Quay:12010204` | One specific platform (Skyss ID) |

> **Tip:** Stops with platforms in multiple directions will return departures from all directions when using `NSR:StopPlace:`. Use a quay ID to filter for a single direction.

#### Finding your stop ID

**Full stops** can be found at [entur.no](https://entur.no) or [stoppested.entur.org](https://stoppested.entur.org). The NSR ID always starts with `NSR:StopPlace:`.

**Platform IDs (quay)** can be found by looking up the stop at [stoppested.entur.org](https://stoppested.entur.org), selecting the correct platform, and copying the quay ID (starts with `NSR:Quay:` or `SKY:Quay:`).

#### Changing settings

Display name and number of departures can be changed at any time without deleting the integration: go to **Settings → Devices & Services → Entur Skyss**, click the stop you want to change, and select **Configure**. The stop/quay ID itself cannot be changed here — to monitor a different stop, add a new integration instance.

### Dashboard cards

Replace `sensor.entur_bergen_busstasjon` with your own sensor (find it under **Developer Tools → States**).

| I want … | Use | Extra install |
|---|---|---|
| a full departure board that tells me when to leave | [Entur Skyss Card](#entur-skyss-card) | Entur Skyss Card |
| a simple list of the next departures | [Simple table](#simple-table) | None |
| something small and compact | [More examples](#more-examples) | Mushroom |

#### Entur Skyss Card

The companion card made for this integration. Enter your walking time, and it counts down to when you need to leave. It has five themes and is set up in a visual editor.

[![Entur Skyss Card](https://raw.githubusercontent.com/Trodah/entur-skyss-card/main/docs/modern.png)](https://github.com/Trodah/entur-skyss-card)

**[Installation, examples and all options →](https://github.com/Trodah/entur-skyss-card#readme)**

#### Simple table

Works in any Home Assistant installation: add a **Markdown** card and paste this.

![Markdown card](custom_components/ha_entur_skyss/docs/dashboard_markdown_card.png)

```yaml
type: markdown
title: 🚌 Departures
content: |
  | Line | Destination | Departure |
  |------|-------------|-----------|
  {% for a in state_attr('sensor.entur_bergen_busstasjon', 'departures') or [] -%}
  | **{{ a.line }}** | {{ a.destination }} | {{ a.minutes }} min |
  {% endfor %}
```

#### More examples

The first three require [Mushroom Cards](https://github.com/piitaya/lovelace-mushroom) (available in HACS). In the first two, the color changes with the time left: teal (> 5 min), orange (3–5 min), red (≤ 2 min).

<details>
<summary><b>Compact card</b> — the next two departures</summary>

![Mushroom card](custom_components/ha_entur_skyss/docs/dashboard_card.png)

```yaml
type: custom:mushroom-template-card
entity: sensor.entur_bergen_busstasjon
primary: >
  {% set d = state_attr(entity, 'departures') %}
  {% if d %}Linje {{ d[0].line }} → {{ d[0].destination }}{% endif %}
secondary: >
  {% set d = state_attr(entity, 'departures') %}
  {% if d %}{{ d[0].minutes }} min{% endif %}
  {% if d and d|length > 1 %}· Neste: linje {{ d[1].line }} om {{ d[1].minutes }} min{% endif %}
icon: mdi:bus-clock
color: >
  {% set m = states(entity)|int(99) %}
  {{ 'red' if m <= 2 else 'orange' if m <= 5 else 'teal' }}
```

</details>

<details>
<summary><b>Badge</b> — just the next departure</summary>

![Mushroom badge](custom_components/ha_entur_skyss/docs/dashboard_badge.png)

```yaml
type: custom:mushroom-template-badge
entity: sensor.entur_bergen_busstasjon
icon: mdi:bus
label: >
  {% set d = state_attr(entity, 'departures') %}
  {% if d %}Linje {{ d[0].line }}{% endif %}
content: "{{ states(entity) }} min"
color: >
  {% set m = states(entity)|int(99) %}
  {{ 'red' if m <= 2 else 'orange' if m <= 5 else 'teal' }}
```

</details>

<details>
<summary><b>Card with a company logo</b> — e.g. Skyss or AtB</summary>

Save the logo ([Skyss](custom_components/ha_entur_skyss/docs/entur_skyss.png) or [AtB](custom_components/ha_entur_skyss/docs/atb.png)) in `config/www/pictures/`, and use the file name in `picture`.

```yaml
type: custom:mushroom-template-card
entity: sensor.entur_bergen_busstasjon
primary: Neste buss mot byen
secondary: >
  {% set d = state_attr(entity, 'departures') %}
  {% if d %}Linje {{ d[0].line }} om {{ d[0].minutes }} min{% endif %}
picture: /local/pictures/atb.png
vertical: true
```

</details>

<details>
<summary><b>Text sensor</b> — one readable sentence, for voice announcements or a single line on the dashboard</summary>

Add this to `templates.yaml` (or under `template:` in `configuration.yaml`). Give each sensor its own `unique_id`.

```yaml
- sensor:
    - name: "Neste buss mot byen"
      unique_id: neste_buss_mot_byen
      state: >
        {% set d = state_attr('sensor.entur_bergen_busstasjon', 'departures') %}
        {% if d %}
        Linje {{ d[0].line }} mot {{ d[0].destination }} om {{ d[0].minutes }} min (kl. {{ d[0].departure_time[11:16] }}).
        {% if d|length > 1 %}Neste: linje {{ d[1].line }} mot {{ d[1].destination }} om {{ d[1].minutes }} min.{% endif %}
        {% else %}
        Ingen avganger
        {% endif %}
```

</details>

### Trips from A to B

An optional extra for journeys with changes. If you only want to see the next bus from a stop, you can skip this section.

Add the integration again and choose **Trip from A to B**. Type the stop names (e.g. `Værnes` and `Rissa skysstasjon`), then pick the right matches. The sensor (`sensor.entur_reise_<name>`) updates every 2 minutes; its state is minutes until the next trip starts.

| Setting | Default | Meaning |
|---|---|---|
| Number of trips | 5 | Trips listed in the `trips` attribute |
| Tight change below | 5 min | A change is *tight* when the margin after walking is below this |
| Long wait from | 30 min | A change is a *long wait* when you stand still at least this long |
| Ticket valid for | 0 (off) | Warns when the last boarding happens after the ticket has expired |

Attributes: `from`, `to`, `next_start`, `next_trip_today` and `trips`. Each trip has:

| Field | Description |
|---|---|
| `start`, `end`, `duration`, `changes` | Times (ISO), minutes, number of changes |
| `legs` | Each vehicle leg: `mode`, `line`, `operator`, `from`, `to`, `departure_time`, `arrival_time`, `delay`, `realtime`, `cancelled`, `situations` |
| `transfers` | Each change: `at`, `wait`, `walk`, `margin` (wait minus walking) |
| `critical_leg` | Index in `legs` of the departure the trip hinges on: the vehicle shared by most suggested trips, rarer modes (boat, train) winning ties |
| `tight`, `min_margin` | A change is tighter than the limit / the smallest margin |
| `long_wait`, `longest_wait` | A change waits longer than the limit / `{at, minutes}` |
| `ticket_needed`, `ticket_too_short` | Minutes from first to last boarding / longer than the ticket |
| `last_today` | This is the last trip today |
| `cancelled`, `situations` | Any leg cancelled / disruption messages |

Trips arriving at the same time are merged into the one that leaves last (least waiting); if that one has a tight change, the latest safe alternative is kept too. The `trips` attribute is not stored in the recorder.

### Troubleshooting

**"Invalid ID" error when adding the integration**
The stop/quay ID must start with `NSR:StopPlace:`, `NSR:Quay:` or `SKY:Quay:`. Check for typos or extra spaces.

**"Stop not found"**
The ID is correctly formatted but doesn't exist in Entur's database. Look it up again at [stoppested.entur.org](https://stoppested.entur.org) to confirm it's correct.

**"Cannot connect to Entur API"**
Home Assistant couldn't reach `api.entur.io` while validating the ID. Check your internet connection and DNS, then try again — this is usually transient.

**Sensor shows "unavailable", "unknown" or no departures**
1. Check **Settings → System → Logs** for messages from `custom_components.ha_entur_skyss`.
2. `No stop data for <id>` in the log — the stop/quay ID may no longer be valid, or the API returned nothing for it.
3. `Entur API error: ...` — a temporary API/network issue. During short outages the sensor keeps the departures it already has; after three failed updates in a row it becomes "unavailable". It retries every 45 seconds and recovers automatically.
4. If departures are empty outside of these errors, the stop may simply have no scheduled departures at the moment (e.g. late night).

**Enable debug logging**

Add this to `configuration.yaml` and restart Home Assistant:

```yaml
logger:
  default: warning
  logs:
    custom_components.ha_entur_skyss: debug
```

---

## Disclaimer

This is an unofficial hobby project, not made or endorsed by Entur, Skyss or AtB. Names and logos belong to their respective owners.

## License

MIT License — see [LICENSE](LICENSE)
