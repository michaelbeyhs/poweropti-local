# poweropti (local) for Home Assistant

Reads live power and energy from a powerfox **poweropti** directly over your LAN: no cloud, no PRO subscription, no API key.
The integration only sends read requests (`getConfig`), so it never changes anything on the device.

Tested against firmware 2.0.2.x (Feb and Sep 2026 builds) with an SML meter.

## Sensors

| Entity | Unit | Notes |
| --- | --- | --- |
| Power | W | Instantaneous power (OBIS 16.7.0) |
| Energy import | kWh | Total import 1.8.0; works in the Energy dashboard |
| Energy export | kWh | 2.8.0, for solar feed-in |
| Energy import tariff 1 / 2 | kWh | 1.8.1 / 1.8.2, disabled by default |
| Last reading | timestamp | Diagnostic |
| WiFi signal | dBm | Diagnostic, disabled by default |

The meter sends a new frame about every 1.15 s. The default update interval is 5 s; change it under **Settings → Devices & services → poweropti (local) → Configure** (minimum 1 s).

## Install

### HACS (custom repository)

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/michaelbeyhs/poweropti-local`, type **Integration**.
2. Install **poweropti (local)** and restart Home Assistant.

### Manual

Copy `custom_components/poweropti_local` into your Home Assistant `config/custom_components/` folder and restart.

## Set up

**Settings → Devices & services → Add integration → poweropti (local)**, then enter the device's IP address.
Home Assistant may also discover it automatically (it advertises itself as `powerfox` over mDNS).

Give the poweropti a fixed IP (DHCP reservation) in your router so the address doesn't change.

## Energy dashboard

**Settings → Dashboards → Energy → Add consumption** → pick *Energy import*. For solar, add *Energy export* under *Return to grid*.

## How it works

The poweropti has an unauthenticated JSON-RPC endpoint at `POST /rpc`. Firmware 2.0.2.x renamed the old live-data
keys to their reversed spellings, which is why older integrations using `latest_data` stopped working:

| Key | Returns |
| --- | --- |
| `atad_tsetal` (was `latest_data`) | JSON frames: unix time, meter number, OBIS code/value pairs |
| `tnerruc` (was `current`) | `"? unixtime power 1.8.0 1.8.1 1.8.2 2.8.0"` |

If a future firmware renames them again, the integration will show as unavailable with an "Invalid Parameter" error in the log.

## Standalone reader

[`reader/`](reader/) has a dependency-free Python script that logs the same values to daily CSV files and can serve
the latest reading as JSON, for use without Home Assistant.

## Research notes

[`docs/index.html`](docs/index.html) documents the local API, the cloud interface, how the live data keys were found,
and security observations. Enable GitHub Pages on the `docs/` folder to read it as a web page.

## Disclaimer

Independent project, not affiliated with powerfox. Uses only the device's local interface on your own network.
