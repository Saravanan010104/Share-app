from __future__ import annotations

import os
import socket
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from pc_app.config import TRANSFER_PORT, CHUNK_SIZE, AES_KEY_SIZE
from pc_app.crypto_utils import AesSession
from pc_app.db import TransferHistory


@dataclass
class TransferProgress:
    file_name: str
    file_size: int
    bytes_transferred: int
    speed_mbps: float


class TransferServer(threading.Thread):
    def __init__(self, download_dir: Path, on_progress: Callable[[TransferProgress], None]):
        super().__init__(daemon=True)
        self.download_dir = download_dir
        self.on_progress = on_progress
        self._stop_event = threading.Event()
        self.sock: socket.socket | None = None

    def stop(self) -> None:
        self._stop_event.set()
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass

    def run(self) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("", TRANSFER_PORT))
        self.sock.listen(5)
        while not self._stop_event.is_set():
            try:
                client, addr = self.sock.accept()
            except OSError:
                break
            threading.Thread(
                target=self.handle_client,
                args=(client, addr),
                daemon=True,
            ).start()

    def handle_client(self, client: socket.socket, addr) -> None:
        f = client.makefile("rwb")
        try:
            # Simple handshake: first 32 bytes AES key (already established via QR+RSA in real flow)
            aes_key = f.read(AES_KEY_SIZE)
            if len(aes_key) != AES_KEY_SIZE:
                return
            session = AesSession(key=aes_key)

            # Next, receive JSON header length and header
            import json, struct

            header_len_bytes = f.read(4)
            if not header_len_bytes:
                return
            (header_len,) = struct.unpack("!I", header_len_bytes)
            header_json = f.read(header_len)
            header = json.loads(header_json.decode("utf-8"))
            file_name = header["fileName"]
            file_size = int(header["fileSize"])

            dest_path = self.download_dir / os.path.basename(file_name)
            th = TransferHistory.create(
                device_name=header.get("deviceName", "Unknown"),
                device_os=header.get("deviceOs", "Android"),
                direction="receive",
                file_name=file_name,
                file_size=file_size,
                status="in_progress",
            )

            start_time = time.time()
            bytes_recv = 0
            with open(dest_path, "wb") as out_f:
                while bytes_recv < file_size:
                    # Receive encrypted chunk length
                    len_bytes = f.read(4)
                    if not len_bytes:
                        break
                    (enc_len,) = struct.unpack("!I", len_bytes)
                    enc_chunk = f.read(enc_len)
                    if not enc_chunk:
                        break
                    chunk = session.decrypt(enc_chunk)
                    out_f.write(chunk)
                    bytes_recv += len(chunk)

                    elapsed = max(time.time() - start_time, 1e-3)
                    speed_mbps = (bytes_recv * 8 / 1_000_000) / elapsed
                    self.on_progress(
                        TransferProgress(
                            file_name=file_name,
                            file_size=file_size,
                            bytes_transferred=bytes_recv,
                            speed_mbps=speed_mbps,
                        )
                    )

            status = "completed" if bytes_recv == file_size else "failed"
            duration = max(time.time() - start_time, 1e-3)
            speed_mbps = (bytes_recv * 8 / 1_000_000) / duration
            th.status = status
            th.finished_at = datetime.utcnow()
            th.speed_mbps = f"{speed_mbps:.2f}"
            th.save()
        finally:
            client.close()


class TransferClient:
    def __init__(self, server_ip: str, download_dir: Path | None = None):
        self.server_ip = server_ip
        self.download_dir = download_dir or Path.cwd()

    def send_file(self, path: Path, device_name: str = "PC", device_os: str = "Windows") -> None:
        import json, struct
        from pc_app.crypto_utils import AesSession
        import os, time

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((self.server_ip, TRANSFER_PORT))
        f = sock.makefile("rwb")

        aes_key = os.urandom(AES_KEY_SIZE)
        session = AesSession(key=aes_key)

        # Send AES key first (in real flow, avoid sending plaintext key!)
        f.write(aes_key)
        f.flush()

        file_size = path.stat().st_size
        header = {
            "fileName": path.name,
            "fileSize": file_size,
            "deviceName": device_name,
            "deviceOs": device_os,
        }
        header_json = json.dumps(header).encode("utf-8")
        f.write(struct.pack("!I", len(header_json)))
        f.write(header_json)
        f.flush()

        start_time = time.time()
        bytes_sent = 0
        with open(path, "rb") as in_f:
            while True:
                chunk = in_f.read(CHUNK_SIZE)
                if not chunk:
                    break
                enc_chunk = session.encrypt(chunk)
                f.write(struct.pack("!I", len(enc_chunk)))
                f.write(enc_chunk)
                bytes_sent += len(chunk)
        f.flush()
        duration = max(time.time() - start_time, 1e-3)
        speed_mbps = (bytes_sent * 8 / 1_000_000) / duration
        print(f"Sent {path.name} ({bytes_sent} bytes) in {duration:.2f}s, {speed_mbps:.2f} Mbps")
        sock.close()
