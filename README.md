# ⚡ poweropti (local) for Home Assistant

**Live power and energy from your powerfox poweropti, read straight over your LAN.**
No cloud round-trip, no PRO subscription, no API key.

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5?logo=homeassistantcommunitystore&logoColor=white)](https://hacs.xyz/docs/faq/custom_repositories/)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.1%2B-18BCF2?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![Local polling](https://img.shields.io/badge/IoT%20class-local%20polling-2ea44f)](#how-it-works)
[![Read-only](https://img.shields.io/badge/device%20access-read--only-2ea44f)](#how-it-works)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

> [!IMPORTANT]
> **Local access was never removed. It was renamed.**
> Firmware 2.0.2.x still answers local live-data requests, but the keys are now spelled backwards:
> `latest_data` became **`atad_tsetal`** and `current` became **`tnerruc`**.
> That's why older integrations suddenly got `Invalid Parameter`. Ask for the reversed name and the data is back, updated about once a second.

## How it works

The poweropti runs an unauthenticated JSON-RPC endpoint at `POST /rpc` on port 80. This integration only calls
`getConfig`, so it never changes anything on the device.

| Key | Was | Returns |
| --- | --- | --- |
| `atad_tsetal` | `latest_data` | JSON frames: unix time, meter number, OBIS code/value pairs |
| `tnerruc` | `current` | `"? unixtime power 1.8.0 1.8.1 1.8.2 2.8.0"` |

**Try it yourself** (macOS or Linux shell). You don't need the meter's IP: it announces itself on your network as `powerfox.local`.
This prints a live reading every second (stop with Ctrl-C), with no extra tools needed:

```bash
while sleep 1; do curl -4s http://powerfox.local/rpc -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"getConfig","params":{"key":"tnerruc"}}' | sed -E 's/.*"result":"([^"]*)".*/\1/' | base64 -d | awk '{printf "%5d W   import %.3f kWh   export %.3f kWh\n", $3, $4/1000, $7/1000}'; done
```

```
  512 W   import 12345.678 kWh   export 0.000 kWh
  509 W   import 12345.678 kWh   export 0.000 kWh
  514 W   import 12345.679 kWh   export 0.000 kWh
```

It reads `tnerruc`, which returns one line of numbers: `? unixtime power_W 1.8.0 1.8.1 1.8.2 2.8.0` (energy in Wh).

**Full data.** `atad_tsetal` returns the same readings as labelled OBIS frames, plus the meter number
(needs [`jq`](https://jqlang.org/)):

```bash
curl -4s http://powerfox.local/rpc -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"getConfig","params":{"key":"atad_tsetal"}}' | jq -r .result | base64 -d | jq -c '.[]'
```

Example output (values and meter number replaced):

```json
{"fc":0,"c":1,"t":1796700000,"m":"<meter number>","div":0,"d":[{"o":"0100010800ff","v":"12345678"},{"o":"0100010801ff","v":"0"},{"o":"0100010802ff","v":"0"},{"o":"0100020800ff","v":"0"}]}
{"fc":0,"c":2,"t":1796700000,"d":[{"o":"0100100700ff","v":"512"}]}
```

| Field | Meaning |
| --- | --- |
| `t` | Unix time of the reading |
| `m` | Meter number (from the meter itself) |
| `d[].o` / `d[].v` | OBIS code (hex) and value. `0100010800ff` = 1.8.0 total import, `0100010801ff`/`…02ff` = tariff 1/2, `0100020800ff` = 2.8.0 export (all Wh); `0100100700ff` = 16.7.0 power (W) |

Notes:
- `-4` matters on macOS: without it, curl waits about 5 s for an IPv6 answer that never comes.
- `.local` names work out of the box on macOS and Windows 10+. On Linux you need Avahi (`nss-mdns`); otherwise use the IP from your router.
- The `Content-Type: application/json` header is required; without it the device answers `-32600`.

![Meter to poweropti to Home Assistant over the LAN, with the cloud connection unchanged](docs/images/architecture.svg)

The cloud connection keeps running as before, so the powerfox app still works alongside this integration.

## How this was found

The renamed keys aren't documented anywhere. They were found by reverse engineering, on my own device:

1. **The companion app.** The powerfox Android app's bundled JavaScript shows the local JSON-RPC protocol: `POST /rpc`, `getConfig`, and the old key names.
2. **The firmware.** I opened the poweropti and wired a 3.3 V USB-UART adapter to the ESP32's GND, TX, RX and GPIO0 pins. Then I dumped the 16 MB flash read-only with `esptool`; nothing was written to the device.
3. **Disassembly.** The firmware's key table no longer contains `latest_data`. It registers `atad_tsetal` instead. A `getConfig` request on the live device confirmed it.

The full write-up is in the [research notes](https://michaelbeyhs.github.io/poweropti-local/). The firmware image itself is not published.

## Credits

- The wiring to reach the ESP32's serial bootloader comes from the simon42 community thread
  [**Powerfox einmal anders!**](https://community.simon42.com/t/powerfox-einmal-anders/9943), where people opened the
  poweropti and flashed ESPHome over the same four pins. Thank you for documenting it.
- Background on the local API breaking came from
  [PowerFox Poweropti lokal auslesen](https://community.simon42.com/t/powerfox-poweropti-lokal-auslesen/70164) and the
  [Home Assistant community poweropti thread](https://community.home-assistant.io/t/poweropti-powerfox-powermeter-integration/344450).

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

## Standalone reader

[`reader/`](reader/) has a dependency-free Python script that logs the same values to daily CSV files and can serve
the latest reading as JSON, for use without Home Assistant.

## FAQ

**What if a firmware update renames the keys again?**
The entities become unavailable and the log shows `Invalid Parameter`. Please open an issue with your firmware version.

**Does this need PRO or an API key?**
No. These keys are read on the device itself; the PRO `/value` endpoint is a separate feature and isn't used.

**Does it work without internet?**
Partly. The poweropti doesn't need the powerfox cloud, but it does need network time: its local web server only
starts once it has synced the clock with `pool.ntp.org`. Tested on firmware 2.0.2.x:

| Situation after a reboot | Local API |
| --- | --- |
| Cloud blocked, NTP reachable | ✅ Works, live data as usual |
| Cloud and NTP blocked | ❌ Port 80 refuses connections (6.5 min observed) |
| NTP unblocked again | ✅ Came up about 35 s later, cloud still blocked |

So if you cut the poweropti off from the internet, leave NTP open (or answer `pool.ntp.org` with a local NTP server).
Not tested yet: whether a device that is already running stops serving data when the internet drops later.

**Which hosts do I block to keep it off the cloud (and away from updates)?**
Block these two names in your router's DNS (e.g. answer them with `0.0.0.0`), and leave `pool.ntp.org` alone:

| Host | Role | Block? |
| --- | --- | --- |
| `powerfox-powerfoxiothub-prod.azure-devices.net` | Azure IoT Hub: data upload, cloud commands, firmware update trigger | ✅ Block |
| `global.azure-devices-provisioning.net` | Azure DPS: the device falls back to it when the hub is unreachable and re-registers | ✅ Block |
| `pool.ntp.org` | Network time; the local API only starts after a time sync | ❌ Keep reachable |

Example for dnsmasq / OpenWrt (`/etc/dnsmasq.conf` or a file in `/etc/dnsmasq.d/`):

```
address=/powerfox-powerfoxiothub-prod.azure-devices.net/0.0.0.0
address=/global.azure-devices-provisioning.net/0.0.0.0
```

In Pi-hole or AdGuard Home, add the same two names to the blocklist. A DNS block only works if the poweropti uses your
router as its DNS server (it takes it from DHCP).

Notes:
- The hub name is the one my device was provisioned to. If yours differs, check your router's DNS log for
  `*.azure-devices.net` lookups from the poweropti's IP.
- Firmware updates are started by a cloud command over the IoT Hub, so with the hub blocked the device never hears about
  an update. The firmware download URL itself comes with that command and isn't fixed in the firmware.
- With the cloud blocked, the powerfox app and portal show no data, and PRO features stop. Local access keeps working.
- Undo it by removing the two lines; the device reconnects within a few minutes (about 140 s in my test).

**Will it interfere with the powerfox app?**
No. It only reads; the device's cloud connection is untouched.

## Research notes

**[Read the research notes](https://michaelbeyhs.github.io/poweropti-local/)** for the local API, the cloud interface, how the live data keys were found,
and security observations. (Source: [`docs/index.html`](docs/index.html).)

## Disclaimer

Independent project, not affiliated with powerfox. Uses only the device's local interface on your own network.
