import enum
from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import Column, Index, UniqueConstraint
from sqlalchemy.types import JSON
from sqlmodel import Field, Relationship, SQLModel


class SignalType(str, enum.Enum):
    wifi_24 = "wifi_24"
    wifi_5 = "wifi_5"
    ble = "ble"
    bt_classic = "bt_classic"
    tpms = "tpms"
    rtl433 = "rtl433"


class DeviceType(str, enum.Enum):
    phone = "phone"
    tablet = "tablet"
    watch = "watch"
    car = "car"
    sensor = "sensor"
    computer = "computer"
    unknown = "unknown"


class TagTarget(str, enum.Enum):
    signal = "signal"
    device = "device"
    person = "person"


class Person(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    label: str = ""
    color: str = "#9FE1CB"
    notes: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)

    devices: List["Device"] = Relationship(back_populates="person")


class Device(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    device_type: DeviceType = DeviceType.unknown
    notes: str = ""
    person_id: Optional[int] = Field(default=None, foreign_key="person.id")
    created_at: datetime = Field(default_factory=datetime.utcnow)

    person: Optional["Person"] = Relationship(back_populates="devices")
    signals: List["Signal"] = Relationship(back_populates="device")


class Signal(SQLModel, table=True):
    __table_args__ = (Index("ix_signal_last_seen", "last_seen"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    kismet_key: str = ""
    mac_or_id: str
    signal_type: SignalType = SignalType.wifi_24
    vendor: str = ""
    first_seen: datetime = Field(default_factory=datetime.utcnow)
    last_seen: datetime = Field(default_factory=datetime.utcnow)
    device_id: Optional[int] = Field(default=None, foreign_key="device.id")
    meta: Optional[dict[str, Any]] = Field(default=None, sa_column=Column("metadata", JSON))

    device: Optional["Device"] = Relationship(back_populates="signals")
    sightings: List["Sighting"] = Relationship(back_populates="signal")


class Sighting(SQLModel, table=True):
    __table_args__ = (Index("ix_sighting_signal_time", "signal_id", "timestamp"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    signal_id: int = Field(foreign_key="signal.id")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    rssi: int = -80
    channel: str = ""

    signal: Optional["Signal"] = Relationship(back_populates="sightings")


class Tag(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("name", "target_type", "target_id", name="uq_tag_target"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    target_type: TagTarget
    target_id: int
