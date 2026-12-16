#!/usr/bin/env python3
"""Sonde RADIUS : teste une vraie authentification et expose des métriques Prometheus."""
import os
import re
import secrets
import subprocess
import time

from prometheus_client import Counter, Gauge, start_http_server

RADIUS_HOST = os.environ.get("RADIUS_HOST", "radius")
AUTH_PORT = int(os.environ.get("RADIUS_AUTH_PORT", "1812"))
STATUS_PORT = int(os.environ.get("RADIUS_STATUS_PORT", "18121"))
INTERVAL = int(os.environ.get("PROBE_INTERVAL", "15"))
SECRETS_DIR = os.environ.get("SECRETS_DIR", "/run/secrets")
PROBE_USER = os.environ.get("PROBE_USER", "sonde_ok")
TIMEOUT = 3
RETRIES = 1

UP = Gauge("radius_up", "1 si FreeRADIUS répond (Accept ou Reject) sur 1812")
STATUS_UP = Gauge("radius_status_up", "1 si le serveur de statut répond sur 18121")
AUTH_OK = Gauge("radius_auth_ok", "1 si le résultat d'authentification est celui attendu", ["case"])
DURATION = Gauge("radius_auth_duration_seconds", "Durée de la dernière requête", ["case"])
CHECKS = Counter("radius_probe_checks", "Nombre de tests", ["case", "result"])
LAST_RUN = Gauge("radius_probe_last_run_timestamp_seconds", "Horodatage du dernier cycle")
FR_STATS = {
    "FreeRADIUS-Total-Access-Requests": Gauge("freeradius_total_access_requests", "Statistique FreeRADIUS"),
    "FreeRADIUS-Total-Access-Accepts": Gauge("freeradius_total_access_accepts", "Statistique FreeRADIUS"),
    "FreeRADIUS-Total-Access-Rejects": Gauge("freeradius_total_access_rejects", "Statistique FreeRADIUS"),
}


def read_secret(name: str) -> str:
    with open(os.path.join(SECRETS_DIR, name), encoding="utf-8") as f:
        return f.read().strip()


def parse_reply(output: str) -> str:
    """Retourne 'accept', 'reject', 'timeout' ou 'error' selon la sortie de radclient."""
    if re.search(r"Received Access-Accept", output):
        return "accept"
    if re.search(r"Received Access-Reject", output):
        return "reject"
    if re.search(r"No reply from server", output, re.IGNORECASE):
        return "timeout"
    return "error"


def parse_stats(output: str) -> dict:
    """Extrait les compteurs FreeRADIUS-Total-* de la réponse au Status-Server."""
    stats = {}
    for name, value in re.findall(r"(FreeRADIUS-Total-[\w-]+)\s*=\s*(\d+)", output):
        stats[name] = int(value)
    return stats


def radclient(attrs: str, port: int, command: str, secret_file: str) -> str:
    """Appelle radclient ; les attributs passent par stdin, le secret par fichier (-S)."""
    cmd = ["radclient", "-x", "-r", str(RETRIES), "-t", str(TIMEOUT),
           "-S", os.path.join(SECRETS_DIR, secret_file),
           f"{RADIUS_HOST}:{port}", command]
    try:
        proc = subprocess.run(cmd, input=attrs, capture_output=True, text=True, timeout=15)
        return proc.stdout + proc.stderr
    except subprocess.TimeoutExpired:
        return "No reply from server (timeout)"


def check_auth(case: str, password: str, expected: str) -> str:
    attrs = (f'User-Name = "{PROBE_USER}", User-Password = "{password}", '
             f'NAS-Identifier = "ct-probe", Message-Authenticator = 0x00')
    start = time.monotonic()
    result = parse_reply(radclient(attrs, AUTH_PORT, "auth", "radius_secret"))
    DURATION.labels(case).set(time.monotonic() - start)
    AUTH_OK.labels(case).set(1 if result == expected else 0)
    CHECKS.labels(case, result).inc()
    return result


def check_status() -> None:
    attrs = "Message-Authenticator = 0x00, FreeRADIUS-Statistics-Type = 0x1f"
    output = radclient(attrs, STATUS_PORT, "status", "status_secret")
    status_ok = parse_reply(output) == "accept"
    STATUS_UP.set(1 if status_ok else 0)
    if not status_ok:
        return  # stats figées à leur dernière valeur (alerte RadiusStatusDown)
    for name, value in parse_stats(output).items():
        if name in FR_STATS:
            FR_STATS[name].set(value)


def main() -> None:
    start_http_server(9100)
    good_password = read_secret("probe_password")
    while True:
        check_status()
        r_valid = check_auth("valid", good_password, "accept")
        r_invalid = check_auth("invalid", secrets.token_urlsafe(16), "reject")
        # Vivant = le serveur a répondu (Accept OU Reject) à au moins un test sur 1812
        UP.set(1 if {r_valid, r_invalid} & {"accept", "reject"} else 0)
        LAST_RUN.set(time.time())
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
