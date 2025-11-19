import socket
from pathlib import Path

APP_NAME = "FastShare PC"

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

TRANSFER_PORT = 50510
DISCOVERY_PORT = 50511
DISCOVERY_BROADCAST_ADDR = "255.255.255.255"

# Chunking / transfer
CHUNK_SIZE = 1024 * 1024  # 1 MiB
MAX_PARALLEL_TRANSFERS = 4

# Crypto
AES_KEY_SIZE = 32  # 256 bits

# For demo purposes; in a real app this would be provisioned more securely.
ANDROID_RSA_PUBLIC_KEY_PEM = b"""-----BEGIN PUBLIC KEY-----\nMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAwq9I0demoKEYONLY1234\nABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCD\nABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCDABCD\nQIDAQAB\n-----END PUBLIC KEY-----\n"""  # placeholder


def get_local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Doesn't have to be reachable
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip
