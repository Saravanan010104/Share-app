from __future__ import annotations

import base64
import json
from io import BytesIO

import qrcode

from pc_app.config import TRANSFER_PORT, AES_KEY_SIZE, get_local_ip, ANDROID_RSA_PUBLIC_KEY_PEM
from pc_app.crypto_utils import generate_rsa_keypair, rsa_encrypt, load_public_key


def generate_pairing_qr_payload() -> dict:
    # In a real app, use RSA to encrypt AES session key for Android.
    # Here we just generate a random key and include it base64-encoded (without RSA encryption for demo).
    import os

    aes_key = os.urandom(AES_KEY_SIZE)
    # Skip RSA encryption to avoid issues with placeholder key
    # In production, encrypt the AES key with Android's RSA public key
    enc_key_placeholder = aes_key  # For demo: just use plain key

    payload = {
        "ip": get_local_ip(),
        "port": TRANSFER_PORT,
        "encKeyB64": base64.b64encode(enc_key_placeholder).decode("ascii"),
        "os": "PC",
        "name": "FastShare PC",
    }
    return payload


def generate_qr_image(payload: dict) -> BytesIO:
    data = json.dumps(payload)
    qr = qrcode.QRCode(version=2, box_size=6, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
