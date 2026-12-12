"""Serialx stream transport for local UARTs, raw TCP bridges and ESPHome proxies."""

from __future__ import annotations

from typing import Any

import serialx


class CRPTransport:
    """Thin connection wrapper; serialx dispatches device URLs by scheme."""

    def __init__(self, url: str, baudrate: int) -> None:
        self.url = url
        self.baudrate = baudrate
        self.reader: Any | None = None
        self.writer: Any | None = None

    async def async_connect(self) -> None:
        try:
            self.reader, self.writer = await serialx.open_serial_connection(
                self.url,
                baudrate=self.baudrate,
                bytesize=8,
                parity=serialx.Parity.NONE,
                stopbits=serialx.StopBits.ONE,
            )
        except serialx.SerialException as err:
            raise ConnectionError(f"Could not connect to CRP transport: {err}") from err

    @property
    def is_connected(self) -> bool:
        """Return whether stream reader and writer are currently open."""
        return self.reader is not None and self.writer is not None

    async def async_write(self, data: bytes) -> None:
        if self.writer is None:
            raise ConnectionError("CRP transport is not connected")
        try:
            self.writer.write(data)
            await self.writer.drain()
        except serialx.SerialException as err:
            raise ConnectionError(f"CRP transport write failed: {err}") from err

    async def async_read(self, size: int = 256) -> bytes:
        if self.reader is None:
            raise ConnectionError("CRP transport is not connected")
        try:
            return await self.reader.read(size)
        except serialx.SerialException as err:
            raise ConnectionError(f"CRP transport read failed: {err}") from err

    async def async_close(self) -> None:
        writer = self.writer
        self.reader = self.writer = None
        if writer is not None:
            try:
                writer.close()
                await writer.wait_closed()
            except (OSError, AttributeError, serialx.SerialException):
                pass
