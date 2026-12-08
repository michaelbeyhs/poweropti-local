"""Polling coordinator for the poweropti (local) integration."""
from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import PoweroptiClient, PoweroptiError, Reading
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


class PoweroptiCoordinator(DataUpdateCoordinator[Reading]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: PoweroptiClient,
                 interval: int) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN,
                         update_interval=timedelta(seconds=interval))
        self.client = client
        self.rssi: int | None = None
        self._polls = 0

    async def _async_update_data(self) -> Reading:
        try:
            reading = await self.client.read()
        except PoweroptiError as err:
            raise UpdateFailed(str(err)) from err
        # Signal strength changes slowly; refresh it about once a minute.
        if self._polls % max(1, int(60 / self.update_interval.total_seconds())) == 0:
            self.rssi = await self.client.rssi()
        self._polls += 1
        return reading
