"""Run unittest discovery with outbound IPv4/IPv6 socket connections disabled."""

from __future__ import annotations

import socket
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class OfflineSocket(socket.socket):
    def connect(self, address: object) -> None:
        if self.family in {socket.AF_INET, socket.AF_INET6}:
            raise RuntimeError("Offline test guard blocked an outbound network connection")
        super().connect(address)

    def connect_ex(self, address: object) -> int:
        if self.family in {socket.AF_INET, socket.AF_INET6}:
            raise RuntimeError("Offline test guard blocked an outbound network connection")
        return super().connect_ex(address)


def _blocked_create_connection(*args: object, **kwargs: object) -> None:
    raise RuntimeError("Offline test guard blocked an outbound network connection")


def main() -> None:
    sys.path.insert(0, str(ROOT))
    socket.socket = OfflineSocket
    socket.create_connection = _blocked_create_connection
    verbosity = 0 if "-q" in sys.argv[1:] else 2
    suite = unittest.defaultTestLoader.discover("tests")
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
