#!/usr/bin/env python3
"""
Standalone Offline Decryptor for Window Asia Central IAM Encrypted Backups (CIAMBK01).
Requires: pip install cryptography

Usage:
    python decrypt_ciam_backup.py ciam_backup_YYYYMMDD_HHMMSS_xxxxxx.tar.gz.enc -o restored.tar.gz
"""
import argparse
import getpass
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MAGIC_HEADER = b"CIAMBK01"
PBKDF2_ITERATIONS = 600_000
SALT_SIZE = 16
NONCE_SIZE = 12


def decrypt_file(src: Path, dst: Path, passphrase: str) -> None:
    blob = src.read_bytes()
    min_len = len(MAGIC_HEADER) + SALT_SIZE + NONCE_SIZE + 16
    if len(blob) < min_len or not blob.startswith(MAGIC_HEADER):
        raise ValueError("Invalid CIAMBK01 encrypted backup file header.")
    pos = len(MAGIC_HEADER)
    salt = blob[pos : pos + SALT_SIZE]
    pos += SALT_SIZE
    nonce = blob[pos : pos + NONCE_SIZE]
    pos += NONCE_SIZE
    ciphertext = blob[pos:]

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    key = kdf.derive(passphrase.encode("utf-8"))
    plaintext = AESGCM(key).decrypt(nonce, ciphertext, MAGIC_HEADER)
    dst.write_bytes(plaintext)


def main() -> None:
    parser = argparse.ArgumentParser(description="Decrypt Central IAM .tar.gz.enc backup offline.")
    parser.add_argument("input_file", help="Path to .tar.gz.enc file")
    parser.add_argument("-o", "--output", help="Output .tar.gz path")
    parser.add_argument("-p", "--passphrase", help="Backup passphrase (omit for interactive prompt)")
    args = parser.parse_args()

    src = Path(args.input_file)
    if not src.exists():
        raise SystemExit(f"Input file not found: {src}")
    out = Path(args.output) if args.output else src.with_suffix("")
    pw = args.passphrase if args.passphrase is not None else getpass.getpass("Enter Backup Passphrase: ")
    decrypt_file(src, out, pw)
    print(f"[OK] Decrypted successfully: {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
