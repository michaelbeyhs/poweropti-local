"""poweropti (local): read a powerfox poweropti over the LAN, without the cloud."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import PoweroptiClient
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
from .coordinator import PoweroptiCoordinator

PLATFORMS = [Platform.SENSOR]

type PoweroptiConfigEntry = ConfigEntry[PoweroptiCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: PoweroptiConfigEntry) -> bool:
    client = PoweroptiClient(entry.data[CONF_HOST], async_get_clientsession(hass))
    interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    coordinator = PoweroptiCoordinator(hass, entry, client, interval)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PoweroptiConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _reload(hass: HomeAssistant, entry: PoweroptiConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
