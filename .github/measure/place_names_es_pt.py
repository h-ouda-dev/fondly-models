#!/usr/bin/env python3
"""Measurement only (nothing is published): how much bigger would Fondra's place-name file get with
Spanish and Portuguese city and region names that differ from the English ones ("Londres", "Lisboa",
"Ciudad de México", "Baviera")?

Same inputs and rules as the app's tools/geodata/build_place_names.py (GeoNames cities1000 +
admin1 regions, alternateNamesV2, no colloquial/historic/qualified names, 2 names per language,
16 per place). For es/pt a name is kept only if, without accents and case, it differs from every
name the place already has in English. Writes a Markdown report.

Data (c) GeoNames (geonames.org), CC BY 4.0.
"""
from __future__ import annotations

import collections
import gzip
import io
import random
import sys
import unicodedata
import zipfile
from pathlib import Path

LANGS = ("ar", "ur", "fa", "hi", "bn", "ru", "uk", "zh", "ja", "ko")
LATIN = ("es", "pt")
PER_LANGUAGE = 2
MAX_NAMES = 16


def lang_of(code: str, langs) -> str | None:
    code = code.lower()
    for lang in langs:
        if code == lang or code.startswith(lang + "-"):
            return lang
    return None


def is_latin(s: str) -> bool:
    return all(ord(ch) < 0x250 or not ch.isalpha() for ch in s)


def fold(s: str) -> str:
    d = unicodedata.normalize("NFKD", s.lower())
    return " ".join("".join(c for c in d if not unicodedata.combining(c)).replace("-", " ").split())


def gz_size(lines: list[str]) -> int:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=9) as fh:
        fh.write(("\n".join(lines) + "\n").encode("utf-8"))
    return len(buf.getvalue())


def main() -> None:
    d, out_path = Path(sys.argv[1]), Path(sys.argv[2])
    keys: dict[int, set[str]] = collections.defaultdict(set)
    pop: dict[int, int] = {}
    for line in open(d / "cities1000.txt", encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        gid = int(f[0])
        keys[gid].add(f[1])
        if f[2] and f[2] != f[1]:
            keys[gid].add(f[2])
        pop[gid] = int(f[14] or 0)
    regions = set()
    for line in open(d / "admin1CodesASCII.txt", encoding="utf-8"):
        f = line.rstrip("\n").split("\t")
        if len(f) >= 4 and f[3].isdigit():
            gid = int(f[3])
            keys[gid].add(f[1])
            if f[2] and f[2] != f[1]:
                keys[gid].add(f[2])
            regions.add(gid)

    found: dict[int, dict[str, list[tuple[bool, str]]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    with zipfile.ZipFile(d / "alternateNamesV2.zip") as z, z.open("alternateNamesV2.txt") as raw:
        for line in io.TextIOWrapper(raw, encoding="utf-8"):
            f = line.rstrip("\n").split("\t")
            if len(f) < 8:
                continue
            lang = lang_of(f[2], LANGS + LATIN)
            if lang is None:
                continue
            gid = int(f[1])
            if gid not in keys or f[6] == "1" or f[7] == "1":
                continue
            name = f[3].strip()
            if not name or any(c in name for c in ",،()（）") or any(c.isdigit() for c in name):
                continue
            if lang in LATIN:
                if not is_latin(name) or fold(name) in {fold(k) for k in keys[gid]}:
                    continue
            elif is_latin(name):
                continue
            found[gid][lang].append((f[4] == "1", name))

    def build(langs, min_pop: int | None) -> tuple[list[str], int, int]:
        out: dict[str, list[str]] = collections.defaultdict(list)
        places = names_added = 0
        for gid, by_lang in found.items():
            latin_ok = min_pop is None or gid in regions or pop.get(gid, 0) >= min_pop
            names = []
            for lang in langs:
                if lang in LATIN and not latin_ok:
                    continue
                picks = sorted(by_lang.get(lang, []), key=lambda x: (not x[0], len(x[1])))
                for _, n in picks[:PER_LANGUAGE]:
                    if n not in names:
                        names.append(n)
            latin = [n for lang in LATIN if latin_ok and lang in langs
                     for _, n in sorted(by_lang.get(lang, []), key=lambda x: (not x[0], len(x[1])))[:PER_LANGUAGE]]
            if latin:
                places += 1
                names_added += len(set(latin))
            for key in keys[gid]:
                merged = out[key]
                for n in names:
                    if n not in merged and len(merged) < MAX_NAMES:
                        merged.append(n)
        return [f"{k}\t{'|'.join(v)}" for k, v in sorted(out.items()) if v], places, names_added

    base, _, _ = build(LANGS, None)
    base_size = gz_size(base)
    rows = []
    for label, min_pop in (("every place (cities1000 + regions)", None), ("towns of 15,000+ and regions", 15000),
                           ("cities of 100,000+ and regions", 100000)):
        lines, places, added = build(LANGS + LATIN, min_pop)
        size = gz_size(lines)
        rows.append(f"| {label} | {places:,} | {added:,} | {base_size / 1e6:.2f} MB | {size / 1e6:.2f} MB | +{(size - base_size) / 1e3:.0f} KB |")

    latin_names = {gid: {lang: [n for _, n in sorted(v.get(lang, []), key=lambda x: (not x[0], len(x[1])))[:PER_LANGUAGE]] for lang in LATIN}
                   for gid, v in found.items() if any(v.get(lang) for lang in LATIN)}
    by_key = {}
    for gid in latin_names:
        for k in keys[gid]:
            by_key.setdefault(k, gid)
    probes = ["London", "Lisbon", "Mexico City", "New York City", "Beijing", "Moscow", "Cairo", "Munich", "Cologne", "Geneva",
              "Florence", "Venice", "Rome", "Athens", "Doha", "Dubai", "Tokyo", "Brussels", "The Hague", "Copenhagen", "Warsaw",
              "Prague", "Vienna", "Milan", "Naples", "Seville", "Bavaria", "Catalonia", "England", "California", "Jerusalem",
              "Mecca", "Istanbul", "Saint Petersburg", "Philadelphia", "New Orleans", "Rio de Janeiro", "Madrid", "Paris", "Guadalajara"]
    rng = random.Random(3)
    smaller = sorted(g for g in latin_names if g not in regions and pop.get(g, 0) < 100000)
    sample = rng.sample(smaller, min(25, len(smaller)))

    report = ["# Spanish and Portuguese place names: size if added to place_names.bin", "",
              f"Current file rebuilt here: {base_size / 1e6:.2f} MB (gzip), {len(base):,} lines.", "",
              "| Places covered | Places with an es/pt name that differs | Names added | Today | With es/pt | Growth |",
              "|---|---|---|---|---|---|", *rows, "",
              "## Probes (es / pt)", ""]
    for p in probes:
        gid = by_key.get(p)
        v = latin_names.get(gid, {}) if gid else {}
        report.append(f"- {p}: es {v.get('es', [])} · pt {v.get('pt', [])}" + ("" if gid else " (no es/pt name that differs)"))
    report += ["", "## 25 random smaller places (quality check)", ""]
    for gid in sample:
        report.append(f"- {sorted(keys[gid])[0]} (pop {pop.get(gid, 0):,}): es {latin_names[gid]['es']} · pt {latin_names[gid]['pt']}")
    out_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))


if __name__ == "__main__":
    main()
