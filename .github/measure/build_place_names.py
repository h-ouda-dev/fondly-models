#!/usr/bin/env python3
"""Names of cities and regions in other scripts, and in Spanish and Portuguese, for searching places in those languages.

Output: app/src/main/assets/geo/place_names.bin, a gzip'd text file (".bin": Android mishandles
".gz" assets). One line per place name as Fondly stores it (GeoNames' name, as in places.bin):

    Doha<TAB>الدوحة|Доха|多哈|दोहा|দোহা|دوحہ|ドーハ|도하

Data (c) GeoNames (geonames.org), CC BY 4.0. Inputs from https://download.geonames.org/export/dump/:
cities1000.zip (unzipped), admin1CodesASCII.txt, countryInfo.txt and alternateNamesV2.zip (read without unzipping).
The "Place names" GitHub workflow (.github/workflows/geodata.yml) runs this and publishes the file
to the `geodata` release, because the cloud sandbox can't reach geonames.org.

Languages: the scripts whose place names don't match the English ones (Arabic, Urdu, Persian,
Hindi, Bengali, Russian, Ukrainian, Chinese, Japanese, Korean), and Spanish and Portuguese where
their name isn't the English one ("Londres", "Lisboa", "Ciudad de México", "Baviera"): towns of
15,000+ and regions, without official long forms ("Comunidad Autónoma de Madrid"), "Ciudad de X"
for X, a name that belongs to a bigger place ("San José" for a small town), or a country's name
("México" for Mexico City, "Panamá" for Panama City: the country stays the country). Countries
themselves come from the phone's own locale data.
"""
from __future__ import annotations

import argparse
import collections
import gzip
import io
import re
import unicodedata
import zipfile
from pathlib import Path

LANGS = ("ar", "ur", "fa", "hi", "bn", "ru", "uk", "zh", "ja", "ko")
# Spanish and Portuguese: Latin script, so only names that differ from the English ones (latin_name).
LATIN = ("es", "pt")
LATIN_MIN_POPULATION = 15000
PER_LANGUAGE = 2
MAX_NAMES = 16
# Spanish and Portuguese names allowed past MAX_NAMES (2 per language).
MAX_LATIN_NAMES = 4

# Official long forms nobody types ("Comunidad Autónoma de Madrid", "Estado Libre de Baviera", "Distrito de
# Lisboa"): names starting with one of these words, folded.
ADMIN_WORDS = {"comunidad", "comunidade", "estado", "provincia", "distrito", "departamento", "region", "regiao", "municipio",
               "concelho", "canton", "condado", "partido", "parroquia", "territorio", "prefeitura", "prefectura", "freguesia"}
# "Ciudad de Apizaco" is just Apizaco; "Ciudad de México" is how people say Mexico City.
CITY_PREFIXES = ("ciudad de", "ciudad del", "cidade de", "cidade do", "cidade da", "villa de", "vila de")


def fold(s: str) -> str:
    """Lower case, accents off, hyphens as spaces (as the app compares Latin names)."""
    d = unicodedata.normalize("NFKD", s.lower())
    return " ".join("".join(c for c in d if not unicodedata.combining(c)).replace("-", " ").split())


def latin_name(name: str, own: set[str], population: int, is_region: bool, biggest: dict[str, int]) -> bool:
    """Whether a Spanish or Portuguese [name] is worth adding to a place whose English names (folded) are [own]."""
    if not is_latin(name):
        return False
    f = fold(name)
    if not f or f in own:
        return False
    if not is_region and population < LATIN_MIN_POPULATION:
        return False
    # A qualified form of the English name ("Alta California", "Comunidad Autónoma de Madrid").
    if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", f) for k in own):
        return False
    if f.split(" ", 1)[0] in ADMIN_WORDS:
        return False
    for p in CITY_PREFIXES:
        if f.startswith(p + " ") and f[len(p) + 1:] in own:
            return False
    # The English name of a bigger place: "San José" must stay San José.
    return biggest.get(f, -1) < population


def lang_of(code: str) -> str | None:
    code = code.lower()
    for lang in LANGS + LATIN:
        if code == lang or code.startswith(lang + "-"):
            return lang
    return None


def is_latin(s: str) -> bool:
    return all(ord(ch) < 0x250 or not ch.isalpha() for ch in s)


def main() -> None:
    global LATIN_MIN_POPULATION
    p = argparse.ArgumentParser()
    p.add_argument("--dir", type=Path, required=True, help="folder with cities1000.txt, admin1CodesASCII.txt, alternateNamesV2.zip")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--latin-min-population", type=int, default=LATIN_MIN_POPULATION,
                   help="smallest town that gets Spanish and Portuguese names (regions always do)")
    a = p.parse_args()
    LATIN_MIN_POPULATION = a.latin_min_population

    keys: dict[int, set[str]] = collections.defaultdict(set)
    population: dict[int, int] = {}
    # The biggest place with each English name (folded), so a Spanish/Portuguese name can't take a bigger place's name.
    biggest: dict[str, int] = {}
    for line in open(a.dir / "cities1000.txt", encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        gid = int(f[0])
        keys[gid].add(f[1])
        if f[2] and f[2] != f[1]:
            keys[gid].add(f[2])
        population[gid] = int(f[14] or 0)
        for k in (f[1], f[2]):
            if k:
                biggest[fold(k)] = max(biggest.get(fold(k), 0), population[gid])
    regions: set[int] = set()
    for line in open(a.dir / "admin1CodesASCII.txt", encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        if len(f) >= 4 and f[3].isdigit():
            keys[int(f[3])].add(f[1])
            if f[2] and f[2] != f[1]:
                keys[int(f[3])].add(f[2])
            regions.add(int(f[3]))
    own = {gid: {fold(k) for k in ks} for gid, ks in keys.items()}
    print(f"places: {len(keys)}")

    # Countries, by GeoNames id and English name: their names in any language aren't given to a city.
    country_ids: set[int] = set()
    country_names: set[str] = set()
    info = a.dir / "countryInfo.txt"
    if info.exists():
        for line in open(info, encoding="utf-8"):
            f = line.rstrip("\n").split("\t")
            if line.startswith("#") or len(f) < 17:
                continue
            country_names.add(fold(f[4]))
            if f[16].isdigit():
                country_ids.add(int(f[16]))

    # geonameid -> lang -> [(preferred, name)]
    found: dict[int, dict[str, list[tuple[bool, str]]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    with zipfile.ZipFile(a.dir / "alternateNamesV2.zip") as z:
        with z.open("alternateNamesV2.txt") as raw:
            for line in io.TextIOWrapper(raw, encoding="utf-8"):
                f = line.rstrip("\n").split("\t")
                if len(f) < 8:
                    continue
                lang = lang_of(f[2])
                if lang is None:
                    continue
                gid = int(f[1])
                if gid in country_ids:
                    if f[6] != "1" and f[7] != "1":
                        country_names.add(fold(f[3]))
                    continue
                if gid not in keys:
                    continue
                if f[6] == "1" or f[7] == "1":  # colloquial, historic
                    continue
                name = f[3].strip()
                # "تورنتو، اوهایو" (Toronto, Ohio) names another place; skip qualified names.
                if not name or any(c in name for c in ",،()（）") or any(c.isdigit() for c in name):
                    continue
                if lang in LATIN:
                    if not latin_name(name, own[gid], population.get(gid, 0), gid in regions, biggest):
                        continue
                elif is_latin(name):
                    continue
                found[gid][lang].append((f[4] == "1", name))

    # A country's name (in any language) stays the country's: "México" isn't Mexico City.
    for langs in found.values():
        for lang in LATIN:
            if lang in langs:
                langs[lang] = [(pref, n) for pref, n in langs[lang] if fold(n) not in country_names]

    out: dict[str, list[str]] = collections.defaultdict(list)
    for gid, langs in found.items():
        names = []
        for lang in LANGS + LATIN:
            picks = sorted(langs.get(lang, []), key=lambda x: (not x[0], len(x[1])))
            for _, n in picks[:PER_LANGUAGE]:
                if n not in names:
                    names.append(n)
        for key in keys[gid]:
            merged = out[key]
            for n in names:
                if n in merged:
                    continue
                # Spanish and Portuguese names come last; the 16 other-script names mustn't crowd them out.
                if len(merged) < MAX_NAMES or (is_latin(n) and sum(map(is_latin, merged)) < MAX_LATIN_NAMES):
                    merged.append(n)

    a.out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{k}\t{'|'.join(v)}" for k, v in sorted(out.items()) if v]
    with gzip.open(a.out, "wt", encoding="utf-8", compresslevel=9) as fh:
        fh.write("# Fondly place names in other scripts, Spanish and Portuguese. Data (c) GeoNames (geonames.org), CC BY 4.0.\n")
        fh.write("\n".join(lines) + "\n")
    print(f"{len(lines)} names -> {a.out} ({a.out.stat().st_size / 1e6:.2f} MB)")
    for probe in ("Doha", "Toronto", "Cairo", "Moscow", "Delhi", "Dhaka", "Karachi", "Beijing", "Ontario", "London", "Lisbon",
                  "Mexico City", "New York City", "Vienna", "Madrid", "California", "Bavaria", "Apizaco", "Tuzuapan"):
        print(probe, out.get(probe, [])[:10])


if __name__ == "__main__":
    main()
