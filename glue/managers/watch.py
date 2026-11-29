from __future__ import annotations

import hashlib
import os
import signal
import sys
import time
import types
from typing import Any

from .base import BaseManager


class WatchManager: # pragma: no cover # No test for WatchManager

    def __init__(self, manager_cls: type[BaseManager], options: dict[str, Any]) -> None:
        self.manager_cls = manager_cls
        self.options = options
        self.last_hash: str | None = None
        self.manager: BaseManager | None = None
        signal.signal(signal.SIGINT, self.signal_handler)

    def process(self) -> None:
        while True:
            current_hash = self.generate_hash()
            if self.last_hash != current_hash:
                self.manager = self.manager_cls(**self.options)
                self.manager.process()
            self.last_hash = current_hash
            time.sleep(0.2)

    def generate_hash(self) -> str:
        """ Return a hash of files and modification times to determine if a
        change has occourred."""

        hash_list: list[str] = []
        for root, _dirs, files in os.walk(self.options['source']):
            for f in sorted([f for f in files if not f.startswith('.')]):
                hash_list.extend((os.path.join(root, f),
                    str(os.path.getmtime(os.path.join(root, f)))))
        hash_value = ''.join(hash_list)

        return hashlib.sha1(hash_value.encode('utf-8')).hexdigest() # ruff: ignore [hashlib-insecure-hash-function]

    def signal_handler(self, signal: int, frame: types.FrameType | None) -> None:
        """ Gracefully close the app if Ctrl+C is pressed."""
        print('You pressed Ctrl+C!')
        sys.exit(0)
