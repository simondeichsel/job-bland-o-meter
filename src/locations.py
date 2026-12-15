"""Location rule: keep jobs in Germany (any city) or remote. Deterministic: no LLM involved.

Arbeitnow's `location` is free text ("Munich, Bavaria", "Berlin, Germany", "Köln", "Homeoffice", "Remote job", "").
A job counts as Germany if the text names the country, one of the 16 federal states, or one of the larger cities
(English and German spellings). A job counts as remote if Arbeitnow's `remote` flag is true, or the location
or title says remote / home office.

Known limits (see contracts.md): small towns that appear without a state or country (e.g. "Zusmarshausen")
are missed, and a remote job may still be restricted to another country; the LLM step quotes the remote policy.
"""

from __future__ import annotations

import re

from src.records import ValidatedJob

COUNTRY = ["germany", "deutschland", "german"]

STATES = [
    "baden-württemberg", "baden-wurttemberg", "bavaria", "bayern", "berlin", "brandenburg", "bremen", "hamburg",
    "hesse", "hessen", "lower saxony", "niedersachsen", "mecklenburg-vorpommern", "mecklenburg-western pomerania",
    "north rhine-westphalia", "nordrhein-westfalen", "nrw", "rhineland-palatinate", "rheinland-pfalz", "saarland",
    "saxony", "sachsen", "saxony-anhalt", "sachsen-anhalt", "schleswig-holstein", "thuringia", "thüringen",
]

CITIES = [
    "munich", "münchen", "muenchen", "cologne", "köln", "koeln", "frankfurt", "stuttgart", "düsseldorf", "duesseldorf",
    "dortmund", "essen", "leipzig", "dresden", "hanover", "hannover", "nuremberg", "nürnberg", "nuernberg", "duisburg",
    "bochum", "wuppertal", "bielefeld", "bonn", "münster", "muenster", "karlsruhe", "mannheim", "augsburg", "wiesbaden",
    "aachen", "kiel", "freiburg", "mainz", "heidelberg", "darmstadt", "potsdam", "regensburg", "ingolstadt", "ulm",
    "erlangen", "wolfsburg", "braunschweig", "magdeburg", "rostock", "lübeck", "luebeck", "kassel", "saarbrücken",
    "jena", "würzburg", "wuerzburg", "osnabrück", "oldenburg", "göttingen", "heilbronn", "walldorf",
]

REMOTE_WORDS = ["remote", "homeoffice", "home office", "home-office", "work from home", "wfh"]


def _word_pattern(words: list[str]) -> re.Pattern:
    # (?<!\w) / (?!\w) instead of \b so words with umlauts or hyphens match as whole words.
    return re.compile(r"(?<!\w)(" + "|".join(re.escape(w) for w in words) + r")(?!\w)", re.IGNORECASE)


_GERMANY = _word_pattern(COUNTRY + STATES + CITIES)
_REMOTE = _word_pattern(REMOTE_WORDS)
_NEGATED_REMOTE = re.compile(
    r"(?<!\w)(?:no|not|non|kein|keine|nicht)[\s-]+(?:fully\s+|100\s*%\s*)?"
    + _REMOTE.pattern,
    re.IGNORECASE,
)


def is_germany(location: str) -> bool:
    return bool(_GERMANY.search(location or ""))


def _mentions_remote(text: str) -> bool:
    # Remove only the negated phrase so "no home office, remote possible" still matches.
    return bool(_REMOTE.search(_NEGATED_REMOTE.sub("", text)))


def is_remote(record: ValidatedJob) -> bool:
    return bool(record.get("remote")) or _mentions_remote(record.get("location") or "") or _mentions_remote(
        record.get("title") or ""
    )


def germany_or_remote(record: ValidatedJob) -> bool:
    """The default location rule for a run."""
    return is_germany(record.get("location") or "") or is_remote(record)


def where(record: ValidatedJob) -> str:
    """Short label for logs: 'Germany', 'remote', 'Germany + remote' or 'other'."""
    de, rem = is_germany(record.get("location") or ""), is_remote(record)
    return "Germany + remote" if de and rem else "Germany" if de else "remote" if rem else "other"
