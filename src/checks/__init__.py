from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Signal(Enum):
    UP = "UP"
    DOWN = "DOWN"
    NEUTRAL = "NEUTRAL"
    NO_SIGNAL = "NO_SIGNAL"


@dataclass
class CheckResult:
    name: str
    signal: Signal
    confidence: float
    details: dict
    error: Optional[str] = None
    kill: bool = False
    kill_reason: Optional[str] = None
    weight: float = 0.0
