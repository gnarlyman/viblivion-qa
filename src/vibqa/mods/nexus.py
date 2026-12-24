"""The Nexus Mods v1 API: whose key it is, and the download of a pinned file.

The key goes to api.nexusmods.com only. The download servers get a separate client without it. Error texts
never contain a link, because Nexus puts the account into its download links.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from vibqa import __version__
from vibqa.config import AppConfig
from vibqa.mods.pins import ModFile, ModPin

API = "https://api.nexusmods.com"
KEY_ENV = "NEXUS_API_KEY"
Progress = Callable[[int, int], None]  # bytes so far, bytes in total

transport: httpx.BaseTransport | None = None  # tests put a fake Nexus here


class NexusError(RuntimeError):
    """Nexus could not do it. The text is for the user."""


class KeyRejected(NexusError):
    """The key is wrong or was revoked."""


class PremiumOnly(NexusError):
    """This account has to download the file in the browser."""


def load_key(cfg: AppConfig) -> str | None:
    """The key saved on the Settings page, else the one in the environment."""
    from vibqa.web import play_keys

    saved = play_keys.load_key(cfg, KEY_ENV)
    if saved:
        return saved
    try:
        return play_keys.clean_api_key(os.environ.get(KEY_ENV, ""))
    except ValueError:
        return None


def is_premium(key: str) -> bool:
    """Check the key with Nexus. Does not count towards the request limit."""
    return bool(_get(key, "/v1/users/validate.json").get("is_premium"))


@dataclass(frozen=True, slots=True)
class Listed:
    """A file on a mod's page."""

    file_id: int
    name: str
    version: str
    category: str  # MAIN, OPTIONAL, OLD_VERSION, ...
    size: int


def mod_page(key: str, game: str, mod_id: int) -> tuple[str, str]:
    """A mod's title and version."""
    info = _get(key, _mod_path(game, mod_id) + ".json")
    if not isinstance(info, dict):
        raise NexusError("Nexus Mods sent an answer without the mod's name. Try again later.")
    return str(info.get("name") or ""), str(info.get("version") or "")


def mod_files(key: str, game: str, mod_id: int) -> list[Listed]:
    """Every file of a mod, old versions included."""
    listing = _get(key, _mod_path(game, mod_id) + "/files.json")
    rows = listing.get("files") if isinstance(listing, dict) else None
    return [
        Listed(
            file_id=int(r["file_id"]),
            name=str(r.get("file_name") or ""),
            version=str(r.get("version") or ""),
            category=str(r.get("category_name") or ""),
            size=int(r.get("size_in_bytes") or (int(r.get("size_kb") or 0) + 1) * 1024),
        )
        for r in rows or ()
    ]


def _mod_path(game: str, mod_id: int) -> str:
    return f"/v1/games/{quote(game, safe='')}/mods/{mod_id}"


def download(key: str, pin: ModPin, file: ModFile, dest: Path, progress: Progress | None = None) -> None:
    """Save a pinned file to `dest`. The caller checks its SHA-256."""
    file_id = file.file_id or _file_id(mod_files(key, pin.game, pin.mod_id), file)
    download_file(key, pin.game, pin.mod_id, file_id, dest, file.size, progress)


def download_file(
    key: str, game: str, mod_id: int, file_id: int, dest: Path, size: int, progress: Progress | None = None
) -> None:
    """Save one file of a mod to `dest`, and stop if it is larger than `size`."""
    links = _get(key, f"{_mod_path(game, mod_id)}/files/{file_id}/download_link.json")
    for link in links if isinstance(links, list) else ():
        url = str(link.get("URI")) if isinstance(link, dict) else ""
        if not url.startswith("https://"):
            continue
        try:
            _save(url, size, dest, progress)
            return
        except (httpx.HTTPError, httpx.InvalidURL):
            continue  # the next download server
    raise NexusError("The download from Nexus Mods failed. Try again.")


def _file_id(listed: list[Listed], file: ModFile) -> int:
    """The ID of a file that was pinned by hand, by its name. Its SHA-256 is checked after the download."""
    same = [f for f in listed if f.name.lower() == file.name.lower()]
    if not same:
        raise NexusError(f"Nexus Mods does not list {file.name!r} any more.")
    return min(same, key=lambda f: abs(f.size - file.size)).file_id


def _agent() -> str:
    return f"vibqa/{__version__}"


def _get(key: str, path: str) -> Any:
    headers = {
        "apikey": key,
        "Accept": "application/json",
        "Application-Name": "vibqa",
        "Application-Version": __version__,
        "User-Agent": _agent(),
    }
    try:
        with httpx.Client(base_url=API, headers=headers, timeout=20.0, transport=transport) as client:
            res = client.get(path)
    except httpx.HTTPError:
        raise NexusError("Nexus Mods could not be reached. Try again.") from None
    if res.status_code == 401:
        raise KeyRejected("Nexus Mods did not accept the API key.")
    if res.status_code == 403 and path.endswith("/download_link.json"):
        raise PremiumOnly("Nexus Mods lets only Premium members download without the browser.")
    if res.status_code == 404:
        raise NexusError("Nexus Mods does not have this file any more.")
    if res.status_code == 429:
        raise NexusError(f"Nexus Mods allows no more requests {_until(res.headers)}.")
    try:
        if res.status_code == 200:
            return res.json()
    except ValueError:
        pass
    raise NexusError(f"Nexus Mods answered with error {res.status_code}. Try again later.")


def _until(headers: httpx.Headers) -> str:
    try:
        reset = datetime.fromisoformat(headers["x-rl-hourly-reset"])
    except (KeyError, ValueError):
        return "for now. Try again in a few minutes"
    return f"until {reset.astimezone():%H:%M}"


def _save(url: str, size: int, dest: Path, progress: Progress | None) -> None:
    timeout = httpx.Timeout(60.0, connect=15.0)
    with (
        httpx.Client(
            headers={"User-Agent": _agent()}, timeout=timeout, follow_redirects=True, transport=transport
        ) as client,
        client.stream("GET", url) as res,
        dest.open("wb") as out,
    ):
        res.raise_for_status()
        done = 0
        for chunk in res.iter_bytes(1 << 20):
            done += len(chunk)
            if done > size:
                raise NexusError("Nexus Mods sent a larger file than expected.")
            out.write(chunk)
            if progress:
                progress(done, size)
