# poweropti local reader

Reads live values from a powerfox poweropti over your LAN, without the cloud and without PRO.
It only sends `getConfig` requests, so it never changes anything on the meter.

Standard library only, Python 3.8+.

## Use

```bash
python3 poweropti_reader.py
```

It finds the meter as `powerfox.local` via mDNS. If that doesn't resolve on your system, pass `--host <meter-ip>`.

Each new reading is printed and appended to `data/poweropti-YYYY-MM-DD.csv`:

```
time,unix,power_w,import_wh,import_t1_wh,import_t2_wh,export_wh
2026-12-08T16:28:20+01:00,1796700000,593,12345678,0,0,0
```

| Option | Meaning |
| --- | --- |
| `--host` | Meter IP or hostname (default `powerfox.local`, or env `POWEROPTI_HOST`) |
| `--interval` | Poll interval in seconds (default 1; the meter sends a new frame about every 1.15 s) |
| `--out DIR` | CSV directory (default `reader/data`) |
| `--no-csv` | Don't write CSV files |
| `--serve PORT` | Serve the latest reading as JSON at `http://127.0.0.1:PORT/latest` |
| `--bind ADDR` | Address for `--serve` (use `0.0.0.0` to expose it on the LAN) |
| `--once` | Print one reading as JSON and exit |
| `--quiet` | Don't print each reading |

On network errors it retries with backoff (up to 60 s) and keeps running. Stop it with Ctrl-C or SIGTERM.

## JSON endpoint

```bash
python3 poweropti_reader.py --serve 8099 --quiet
curl http://127.0.0.1:8099/latest
```

```json
{"reading": {"unix": 1796700004, "time": "2026-12-08T16:28:24+01:00", "power_w": 594,
             "import_wh": 12345679, "import_t1_wh": 0, "import_t2_wh": 0, "export_wh": 0,
             "meter": "..."},
 "last_ok": "2026-12-08T16:28:25+01:00", "last_error": null}
```

Home Assistant example (REST sensor):

```yaml
sensor:
  - platform: rest
    name: Power
    resource: http://<reader-host>:8099/latest
    value_template: "{{ value_json.reading.power_w }}"
    unit_of_measurement: W
    device_class: power
    scan_interval: 5
```

## How it works

Firmware 2.0.2.x renamed the old local keys to their reversed spellings:

| Key | Returns |
| --- | --- |
| `atad_tsetal` (was `latest_data`) | JSON frames: `t` unix time, `m` meter number, `d` list of `{o: OBIS hex, v: value}` |
| `tnerruc` (was `current`) | `"? unixtime power_W 1.8.0 1.8.1 1.8.2 2.8.0"` |

The reader uses `atad_tsetal` and falls back to `tnerruc`. Energy values are in Wh, power in W.
If a future firmware renames the keys again, the reader will report `Invalid Parameter`.

## Run it permanently (macOS)

To keep it running in the background, create a launchd agent that starts
`/usr/bin/python3 /path/to/poweropti_reader.py --host <ip> --quiet --serve 8099`,
or run it on an always-on machine (Raspberry Pi, NAS) with systemd.
