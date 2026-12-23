#!/usr/bin/env python3
import hashlib
import hmac
import json
import os
import time
from pathlib import Path

WINDOW_SEC = 30
NONCE_STORE = Path("/var/lib/diagnostic/seen_nonces.json")


def load_nonces() -> dict:
    if not NONCE_STORE.exists():
        return {}
    return json.loads(NONCE_STORE.read_text(encoding="utf-8"))


def save_nonces(nonces: dict) -> None:
    NONCE_STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = NONCE_STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(nonces), encoding="utf-8")
    os.replace(tmp, NONCE_STORE)


def sign_handshake(repo_id: str, peer_id: str, policy_bytes: bytes, secret: bytes) -> dict:
    ts = int(time.time())
    nonce = os.urandom(16).hex()
    policy_hash = hashlib.sha256(policy_bytes).hexdigest()
    payload = f"{repo_id}|{peer_id}|{ts}|{nonce}|{policy_hash}".encode("utf-8")
    sig = hmac.new(secret, payload, hashlib.sha256).hexdigest()
    return {
        "repo_id": repo_id,
        "peer_id": peer_id,
        "ts": ts,
        "nonce": nonce,
        "policy_sha256": policy_hash,
        "sig": sig,
    }


def verify_handshake(msg: dict, expected_peer: str, policy_bytes: bytes, secret: bytes) -> bool:
    now = int(time.time())
    if msg.get("peer_id") != expected_peer:
        return False
    if abs(now - int(msg.get("ts", 0))) > WINDOW_SEC:
        return False

    policy_hash = hashlib.sha256(policy_bytes).hexdigest()
    if msg.get("policy_sha256") != policy_hash:
        return False

    nonce = msg.get("nonce", "")
    nonces = load_nonces()
    # Prune expired entries
    nonces = {k: v for k, v in nonces.items() if now - v <= WINDOW_SEC * 2}
    if not nonce or nonce in nonces:
        return False

    payload = (
        f"{msg['repo_id']}|{msg['peer_id']}|{msg['ts']}|{nonce}|{policy_hash}"
    ).encode("utf-8")
    expected_sig = hmac.new(secret, payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, msg.get("sig", "")):
        return False

    nonces[nonce] = now
    save_nonces(nonces)
    return True
