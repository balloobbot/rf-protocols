"""Encoder for Falmec cooker-hood RF remotes.

433.92 MHz OOK, biphase (each bit is a space+mark pair: ``1`` is a short
space then a long mark, ``0`` is a long space then a short mark).

Reverse-engineered from a Falmec hood remote with light, a 4-speed fan and a
15-minute auto-off timer. Every frame carries the full device state: light,
fan speed and timer are independent bits and no checksum is present, so any
state is composed directly rather than recorded as fixed button codes. RFXCOM
lists Falmec as a ``Fan`` subtype, which corroborates the fixed-code
(non-rolling) nature.

The frame is 16 biphase cells, handled here as a 16-bit value sent MSB first.
Cells 6, 7 and 8 hold the fan speed as a 3-bit value (0..4), cell 9 the light
and cell 10 the timer. The remaining cells hold the transmission code of the
remote. Remotes ship with a common default code, and the user can generate a
new one on the remote.

References:
- https://github.com/Kalmend/falmec_radio (default code)
- https://github.com/Kristokarp/falmec-hob2hood (default code)
- https://github.com/milasevicius/miele-hob-to-falmec-hood (code 0xB406)
"""

from __future__ import annotations

from typing import override

from . import ModulationType, RadioFrequencyCommand

_FREQUENCY = 433_920_000
_REPEAT_COUNT = 8
# Biphase symbol durations measured on the remote (long is ~2x short).
_SHORT_US = 320
_LONG_US = 620
_INTER_FRAME_US = 10_000

_FRAME_CELLS = 16
_FAN_SHIFT = 7
_LIGHT_SHIFT = 6
_TIMER_SHIFT = 5
_STATE_MASK = 0x03E0
_MAX_FAN_SPEED = 4
_DEFAULT_ADDRESS = 0x8004


class FalmecCookerHoodCommand(RadioFrequencyCommand):
    """Encode a Falmec cooker-hood RF remote frame.

    Carries the full target state. The hood acts on absolute state, so the fan
    can be set to any speed directly, including straight to off.

    ``address`` is the frame of the remote with the fan, light and timer off. It
    defaults to the factory code.
    """

    light: bool
    fan_speed: int
    timer: bool
    address: int

    def __init__(
        self,
        *,
        light: bool,
        fan_speed: int,
        timer: bool,
        address: int = _DEFAULT_ADDRESS,
    ) -> None:
        """Initialize the Falmec command."""
        if fan_speed < 0 or fan_speed > _MAX_FAN_SPEED:
            raise ValueError("fan_speed must be in range 0..4")
        if address < 0 or address >= (1 << _FRAME_CELLS):
            raise ValueError(f"address must fit in {_FRAME_CELLS} bits")
        if address & _STATE_MASK:
            raise ValueError("address must not set the fan, light or timer bits")

        super().__init__(
            frequency=_FREQUENCY,
            modulation=ModulationType.OOK,
            repeat_count=_REPEAT_COUNT,
        )
        self.light = light
        self.fan_speed = fan_speed
        self.timer = timer
        self.address = address

    @override
    def get_raw_timings(self) -> list[int]:
        """Compute the frame timings as signed mark/space microseconds."""
        frame = (
            self.address
            | self.fan_speed << _FAN_SHIFT
            | self.light << _LIGHT_SHIFT
            | self.timer << _TIMER_SHIFT
        )

        timings: list[int] = [_SHORT_US]  # leading start mark
        for i in range(_FRAME_CELLS - 1, -1, -1):
            if (frame >> i) & 1:
                timings += [-_SHORT_US, _LONG_US]
            else:
                timings += [-_LONG_US, _SHORT_US]
        timings.append(-_INTER_FRAME_US)
        return timings
