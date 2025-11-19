from __future__ import annotations

import json
import socket
import threading
import time
from dataclasses import dataclass
from typing import Callable

from pc_app.config import DISCOVERY_BROADCAST_ADDR, DISCOVERY_PORT, APP_NAME, get_local_ip


@dataclass
class DiscoveredDevice:
    device_id: str
    name: str
    os: str
    ip: str
    port: int
    connection_type: str


class DiscoveryBroadcaster(threading.Thread):
    def __init__(self, device_id: str, transfer_port: int, stop_event: threading.Event):
        super().__init__(daemon=True)
        self.device_id = device_id
        self.transfer_port = transfer_port
        self.stop_event = stop_event

    def run(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        payload = {
            "type": "DISCOVER_ANNOUNCE",
            "deviceId": self.device_id,
            "name": APP_NAME,
            "os": "Windows/Linux/macOS",
            "ip": get_local_ip(),
            "port": self.transfer_port,
            "connectionType": "LAN",
        }
        data = json.dumps(payload).encode("utf-8")
        while not self.stop_event.is_set():
            try:
                sock.sendto(data, (DISCOVERY_BROADCAST_ADDR, DISCOVERY_PORT))
            except OSError:
                pass
            self.stop_event.wait(2.0)
        sock.close()


class DiscoveryListener(threading.Thread):
    def __init__(self, on_device: Callable[[DiscoveredDevice], None], stop_event: threading.Event):
        super().__init__(daemon=True)
        self.on_device = on_device
        self.stop_event = stop_event

    def run(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", DISCOVERY_PORT))
        sock.settimeout(1.0)
        while not self.stop_event.is_set():
            try:
                data, addr = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                msg = json.loads(data.decode("utf-8"))
            except json.JSONDecodeError:
                continue
            if msg.get("type") != "DISCOVER_ANNOUNCE":
                continue
            dev = DiscoveredDevice(
                device_id=msg.get("deviceId", ""),
                name=msg.get("name", "Unknown"),
                os=msg.get("os", "Unknown"),
                ip=msg.get("ip") or addr[0],
                port=int(msg.get("port", 50510)),
                connection_type=msg.get("connectionType", "LAN"),
            )
            self.on_device(dev)
        sock.close()
