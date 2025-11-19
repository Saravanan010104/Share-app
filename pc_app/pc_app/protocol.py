from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from typing import Any, BinaryIO


HEADER_STRUCT = struct.Struct("!I")  # 4-byte length prefix


@dataclass
class Message:
    type: str
    payload: dict[str, Any]

    def to_bytes(self) -> bytes:
        body = json.dumps({"type": self.type, "payload": self.payload}).encode("utf-8")
        return HEADER_STRUCT.pack(len(body)) + body

    @staticmethod
    def from_stream(stream: BinaryIO) -> "Message | None":
        header = stream.read(HEADER_STRUCT.size)
        if not header:
            return None
        (length,) = HEADER_STRUCT.unpack(header)
        body = stream.read(length)
        if not body:
            return None
        obj = json.loads(body.decode("utf-8"))
        return Message(type=obj["type"], payload=obj["payload"])
