"""Retry a Wikidata capture within a persistent wall-clock window."""

from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from subprocess import TimeoutExpired
from time import sleep, time

from .retrieval import read_snapshot
from .storage import read_json, write_bytes, write_json


TEMPORARY_FAILURE = 75


def _utc(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="seconds")


def wait_for_snapshot(attempt, snapshot, directory, *, minutes, clock=time, sleeper=sleep):
    """Run one attempt at a time, saving the deadline, progress and completed snapshot."""
    if not isfinite(minutes) or minutes <= 0:
        raise ValueError("The Wikidata retry window must be positive")
    directory, snapshot = Path(directory), Path(snapshot)
    status_path = directory / "estado.json"
    backup = directory / "snapshot.json"
    pause_path = directory / "request-cache" / "pause.json"
    directory.mkdir(parents=True, exist_ok=True)
    if status_path.exists():
        status = read_json(status_path)
    else:
        started = clock()
        status = {"started_at": started, "deadline": started + minutes * 60,
                  "attempts": 0, "consecutive_failures": 0, "next_attempt": started}

    def save(state, **details):
        status.update(status=state, deadline_utc=_utc(status["deadline"]),
                      updated_utc=_utc(clock()), **details)
        write_json(status_path, status, immutable=False)

    if backup.exists():
        read_snapshot(backup, 15)
        payload = backup.read_bytes()
        if not snapshot.exists() or snapshot.read_bytes() != payload:
            write_bytes(snapshot, payload, immutable=False)
        save("complete", next_attempt_utc=None)
        return snapshot

    if not snapshot.exists():
        print(f"Captura de Wikidata hasta {_utc(status['deadline'])} (UTC).", flush=True)
        while True:
            now = clock()
            server_pause = read_json(pause_path).get("resume_after", 0) if pause_path.is_file() else 0
            next_attempt = max(status["next_attempt"], server_pause)
            if now >= status["deadline"] or next_attempt >= status["deadline"]:
                save("expired", next_attempt_utc=_utc(next_attempt))
                print("Fin del plazo de captura. Se conserva el avance.", flush=True)
                return None
            if now < next_attempt:
                save("waiting", next_attempt_utc=_utc(next_attempt))
                print(f"Próximo intento {_utc(next_attempt)} (UTC).", flush=True)
                while (delay := next_attempt - clock()) > 0:
                    sleeper(min(60, delay))
                continue
            status["attempts"] += 1
            save("running", next_attempt_utc=None)
            try:
                code = attempt(status["deadline"] - now)
            except TimeoutExpired:
                save("expired")
                print("Fin del plazo de captura. Se conserva el avance.", flush=True)
                return None
            completed = sum(1 for _ in (snapshot.parent / "searches").glob("*.json"))
            status["search_checkpoints"] = completed
            if code == 0 and snapshot.is_file():
                break
            if code != TEMPORARY_FAILURE:
                save("failed", returncode=code)
                raise RuntimeError(f"Wikidata capture stopped with code {code}; see the capture log")
            failures = status["consecutive_failures"] + 1
            if completed > status.get("previous_search_checkpoints", 0):
                failures = 1
            delay = min(900, 120 * 2 ** min(failures - 1, 3))
            next_attempt = clock() + delay
            save("paused", next_attempt=next_attempt, next_attempt_utc=_utc(next_attempt),
                 consecutive_failures=failures, previous_search_checkpoints=completed)

    read_snapshot(snapshot, 15)
    write_bytes(backup, snapshot.read_bytes(), immutable=False)
    save("complete", next_attempt_utc=None)
    return snapshot
