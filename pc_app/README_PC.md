# FastShare PC App

Python-based desktop companion app for ultra-fast offline file transfer with Android.

## Features
- Shows QR code for pairing
- Discovers nearby Android devices via UDP broadcast
- Acts as TCP server for file transfer
- AES-256-GCM encrypted communication, RSA-assisted key exchange
- Multi-threaded, chunked file transfers with progress and speed reporting

## Running

```bash
pip install -r requirements.txt
python -m pc_app.main
```
