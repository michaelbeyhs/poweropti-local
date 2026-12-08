"""Read-only client for the poweropti local JSON-RPC API.

Only `getConfig` is ever sent, so the client cannot change the device.
Firmware 2.0.2.x registers the live-data keys with reversed names.
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field

import aiohttp

KEY_FULL = "atad_tsetal"   # formerly "latest_data": JSON frames with OBIS codes
KEY_COMPACT = "tnerruc"    # formerly "current": "? unix power 1.8.0 1.8.1 1.8.2 2.8.0"

OBIS = {
    "0100100700ff": "power",      # 16.7.0 instantaneous power, W
    "0100010700ff": "power",      # 1.7.0 on some meters
    "0100010800ff": "import",     # 1.8.0 total import, Wh
    "0100010801ff": "import_t1",  # 1.8.1
    "0100010802ff": "import_t2",  # 1.8.2
    "0100020800ff": "export",     # 2.8.0 total export, Wh
}


class PoweroptiError(Exception):
    """Communication or protocol error."""


@dataclass
class Reading:
    timestamp: int | None = None
    meter_id: str | None = None
    values: dict[str, int] = field(default_factory=dict)


class PoweroptiClient:
    def __init__(self, host: str, session: aiohttp.ClientSession, timeout: float = 5.0) -> None:
        self._url = f"http://{host}/rpc"
        self._session = session
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    async def get_config(self, key: str) -> str:
        payload = {"jsonrpc": "2.0", "id": 1, "method": "getConfig", "params": {"key": key}}
        try:
            async with self._session.post(self._url, json=payload, timeout=self._timeout) as resp:
                reply = json.loads(await resp.text() or "{}")
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise PoweroptiError(f"{key}: {err}") from err
        if "result" not in reply:
            raise PoweroptiError(f"{key}: {reply.get('error')}")
        return base64.b64decode(reply["result"]).decode(errors="replace")

    async def box_id(self) -> str:
        return (await self.get_config("box_id")).strip()

    async def read(self) -> Reading:
        raw = await self.get_config(KEY_FULL)
        if raw.strip():
            return parse_full(raw)
        return parse_compact(await self.get_config(KEY_COMPACT))

    async def rssi(self) -> int | None:
        try:
            return int(await self.get_config("wifi_rssi"))
        except (PoweroptiError, ValueError):
            return None


def parse_full(raw: str) -> Reading:
    try:
        frames = json.loads(raw)
    except ValueError as err:
        raise PoweroptiError(f"bad payload: {err}") from err
    reading = Reading()
    for frame in frames:
        if "t" in frame:
            reading.timestamp = max(reading.timestamp or 0, int(frame["t"]))
        if frame.get("m"):
            reading.meter_id = frame["m"]
        for item in frame.get("d", []):
            name = OBIS.get(str(item.get("o", "")).lower())
            if name is not None:
                try:
                    reading.values[name] = int(item["v"])
                except (KeyError, ValueError):
                    continue
    return reading


def parse_compact(raw: str) -> Reading:
    f = raw.split()
    if len(f) < 7:
        return Reading()
    try:
        return Reading(timestamp=int(f[1]), values={
            "power": int(f[2]), "import": int(f[3]), "import_t1": int(f[4]),
            "import_t2": int(f[5]), "export": int(f[6])})
    except ValueError:
        return Reading()
