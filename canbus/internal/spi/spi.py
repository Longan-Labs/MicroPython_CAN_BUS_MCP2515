try:
    from typing import Any, Optional
except ImportError:
    pass

import time

try:
    from pyb import Pin
except ImportError:
    from machine import Pin

from . import SPI_DEFAULT_BAUDRATE, SPI_DUMMY_INT, SPI_TRANSFER_LEN, SPI_HOLD_US


class SPI:
    def __init__(self, cs: int, baudrate: int = SPI_DEFAULT_BAUDRATE) -> None:
        self._SPICS = Pin(cs, Pin.OUT)
        self._SPI = self.init(baudrate=baudrate)  # type: Any
        self._tx = bytearray(SPI_TRANSFER_LEN)
        self._rx = bytearray(SPI_TRANSFER_LEN)
        self.end()

    def init(self, baudrate: int) -> Any:
        raise NotImplementedError

    def start(self) -> None:
        self._SPICS.value(0)
        time.sleep_us(SPI_HOLD_US)  # type: ignore

    def end(self) -> None:
        self._SPICS.value(1)
        time.sleep_us(SPI_HOLD_US)  # type: ignore

    def transfer(self, value: int = SPI_DUMMY_INT, read: bool = False) -> Optional[int]:
        """Transfer one byte, with per-instance preallocated SPI buffers."""
        self._tx[0] = value
        if read:
            self._SPI.write_readinto(self._tx, self._rx)
            return self._rx[0]
        self._SPI.write(self._tx)
        return None
