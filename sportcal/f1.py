"""Source Jolpica (successeur d'Ergast) : Grands Prix de F1 + podium."""
from __future__ import annotations

from datetime import datetime, timezone

from .common import DURATION_MIN, EMOJI, Event, get_json

BASE = "https://api.jolpi.ca/ergast/f1"
FR = {
    "Australian": "Australie", "Chinese": "Chine", "Japanese": "Japon", "Bahrain": "Bahreïn",
    "Saudi Arabian": "Arabie saoudite", "Miami": "Miami", "Canadian": "Canada", "Monaco": "Monaco",
    "Spanish": "Espagne", "Barcelona-Catalunya": "Barcelone", "Austrian": "Autriche",
    "British": "Grande-Bretagne", "Belgian": "Belgique", "Hungarian": "Hongrie", "Dutch": "Pays-Bas",
    "Italian": "Italie", "Madrid": "Madrid", "Azerbaijan": "Azerbaïdjan", "Singapore": "Singapour",
    "United States": "États-Unis", "Mexico City": "Mexico", "São Paulo": "Brésil", "Brazilian": "Brésil",
    "Las Vegas": "Las Vegas", "Qatar": "Qatar", "Abu Dhabi": "Abu Dhabi", "Emilia Romagna": "Émilie-Romagne",
    "United Arab Emirates": "Abu Dhabi", "Brazil": "Brésil", "Mexico": "Mexique", "Spain": "Espagne",
    "Italy": "Italie", "Belgium": "Belgique", "Netherlands": "Pays-Bas", "Hungary": "Hongrie",
    "Austria": "Autriche", "Canada": "Canada", "Japan": "Japon", "China": "Chine", "Australia": "Australie",
    "Saudi Arabia": "Arabie saoudite", "Bahrain": "Bahreïn", "Azerbaijan": "Azerbaïdjan",
    "United Kingdom": "Grande-Bretagne", "Great Britain": "Grande-Bretagne",
}


def fetch(start: datetime, end: datetime, log: dict) -> list[Event]:
    try:
        out = _fetch_jolpica(start, end, log)
    except Exception as exc:
        log["jolpica"] = str(exc)
        out = None
    if out is None:
        out = _fetch_openf1(start, end, log)   # lève une erreur si tout échoue → on garde l'ancien
    return out


OPENF1 = "https://api.openf1.org/v1"


def _fetch_openf1(start, end, log):
    now = datetime.now(timezone.utc)
    out = []
    for year in sorted({start.year, end.year}):
        sessions = get_json(f"{OPENF1}/sessions", {"year": year, "session_name": "Race"}, pause=0.5)
        for se in sessions:
            st = datetime.fromisoformat(se["date_start"]).astimezone(timezone.utc)
            if not (start <= st <= end):
                continue
            name = se.get("country_name") or se.get("location") or "?"
            if name in ("United States", "USA"):          # Miami, Austin, Las Vegas…
                name = {"Austin": "États-Unis"}.get(se.get("location"), se.get("location") or name)
            name = FR.get(name, name)
            title = f"{EMOJI['f1']} GP {name}"
            desc = [f"🏆 Formule 1 {year}", se.get("circuit_short_name", "")]
            state = "pre"
            if st < now:
                try:
                    res = sorted(get_json(f"{OPENF1}/session_result", {"session_key": se["session_key"]}, pause=0.5),
                                 key=lambda r: r.get("position") or 99)[:3]
                    drv = {d["driver_number"]: d for d in get_json(f"{OPENF1}/drivers", {"session_key": se["session_key"]}, pause=0.5)}
                    pod = [f"{drv.get(r['driver_number'], {}).get('last_name', r['driver_number'])} ({drv.get(r['driver_number'], {}).get('team_name', '')})" for r in res]
                    if pod:
                        state = "post"
                        title += f" · 🏆 {pod[0]}"
                        desc += ["", "Podium :"] + [f"{m} {p}" for m, p in zip(["🥇", "🥈", "🥉"], pod)]
                except Exception:
                    pass
            out.append(Event(
                uid=f"f1-{year}-{se.get('meeting_key')}", sport="f1", title=title, start=st,
                duration_min=DURATION_MIN["f1"], description="\n".join(x for x in desc if x is not None),
                location=", ".join(x for x in [se.get("location"), se.get("country_name")] if x), state=state,
            ))
    log["source"] = "openf1"
    return out


def _fetch_jolpica(start: datetime, end: datetime, log: dict):
    now = datetime.now(timezone.utc)
    out = []
    for year in sorted({start.year, end.year}):
        try:
            data = get_json(f"{BASE}/{year}.json", {"limit": 100}, pause=0.3)
        except Exception as exc:
            log.setdefault("avertissements", []).append(str(exc))
            continue
        ok_years = log.setdefault("_ok", 0) + 1
        log["_ok"] = ok_years
        races = data["MRData"]["RaceTable"]["Races"]
        log[str(year)] = len(races)
        for r in races:
            tbc = not r.get("time")
            st = datetime.fromisoformat(f"{r['date']}T{r.get('time', '14:00:00Z')}".replace("Z", "+00:00"))
            st = st.astimezone(timezone.utc)
            if not (start <= st <= end):
                continue
            name = r["raceName"].replace(" Grand Prix", "")
            name = FR.get(name, name)
            loc = r.get("Circuit", {})
            title = f"{EMOJI['f1']} GP {name}"
            desc = [f"🏆 Formule 1 {year} – manche {r['round']}", loc.get("circuitName", "")]
            if tbc:
                desc.append("⏰ Horaire à confirmer")
            state = "pre"
            if st < now:
                pod = _podium(year, r["round"])
                if pod:
                    state = "post"
                    title += f" · 🏆 {pod[0]}"
                    desc += ["", "Podium :"] + [f"{m} {p}" for m, p in zip(["🥇", "🥈", "🥉"], pod)]
            l = loc.get("Location", {})
            out.append(Event(
                uid=f"f1-{year}-{r['round']}", sport="f1", title=title, start=st,
                duration_min=DURATION_MIN["f1"], description="\n".join(x for x in desc if x is not None),
                location=", ".join(x for x in [l.get("locality"), l.get("country")] if x),
                url=r.get("url", ""), state=state,
            ))
    if not log.pop("_ok", 0):
        return None
    log["source"] = "jolpica"
    return out


def _podium(year, rnd):
    try:
        data = get_json(f"{BASE}/{year}/{rnd}/results.json", {"limit": 3}, pause=0.3)
        res = data["MRData"]["RaceTable"]["Races"][0]["Results"][:3]
    except Exception:
        return None
    return [f"{x['Driver']['familyName']} ({x['Constructor']['name']})" for x in res]
