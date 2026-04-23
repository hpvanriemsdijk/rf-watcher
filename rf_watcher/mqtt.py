"""MQTT publisher — stub when mqtt_enabled is False."""

from __future__ import annotations

from rf_watcher.config import settings


async def publish(topic: str, payload: str) -> None:
    if not settings.mqtt_enabled:
        return
    # Future: aiomqtt client publish
    pass
