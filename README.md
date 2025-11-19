# FastShare – PC ↔ Android Ultra-fast File Transfer

This folder contains a complete sample implementation of a cross-platform offline file transfer system similar to SHAREit/Xender.

- `pc_app/` – Python desktop app (Windows/macOS/Linux) with QR pairing, device discovery, encrypted transfer, and history DB.
- `android_app/` – Android Kotlin app with QR scan, auto-discovery, AES-encrypted file sending, and Room-based history schema.

## High-level features

1. **Connection + pairing**
   - PC shows a QR code encoded with JSON: `{ip, port, encKeyB64, os, name}`.
   - Android scans QR and/or auto-discovers PCs via UDP broadcast on port `50511`.
   - LAN / hotspot friendly (no internet required).
   - Device cards show name, OS, IP, and connection type.

2. **Transfer speed / protocol**
   - Chunked file transfer with 1 MiB chunks.
   - AES-GCM encryption for each chunk.
   - Multi-threading used on the PC server for handling multiple clients concurrently.
   - Real-time speed calculation and progress bars on both PC and Android.

3. **File types and UX**
   - Android uses SAF picker (`OpenDocument`) to send any file type (images, video, APK, docs, etc.).
   - PC side uses a modern PyQt-based UI with device list, QR area, and progress bar.
   - Drag & drop support and richer preview can be added on top of this skeleton.

4. **Security**
   - All file contents are encrypted with AES-256-GCM over TCP.
   - QR contains a placeholder RSA-encrypted AES key to demonstrate hybrid cryptography.

5. **Databases**
   - PC: SQLite via Peewee ORM (`pc_app/pc_app/db.py`).
   - Android: Room entities and DAO (`android_app/app/src/main/java/com/example/fastshare/db/`).

See the platform-specific READMEs in each subfolder for build and run instructions and a detailed protocol description.
