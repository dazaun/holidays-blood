#!/usr/bin/env python3
"""Compares this library with the Python original, vacanza/holidays, and lists every difference.

    PYTHONPATH=/path/to/holidays-python:/path/to/its/dependencies python3 -B compare.py
    python3 -B compare.py --from 2020 --to 2030 AT DE

It builds the program in `compare/` with `blood` and runs it and the original for the same years:

* places: the countries, their first years, the subdivisions and their aliases
* days: every holiday with its names, for each subdivision, observed setting and language
* work: the working days in every five days of a year, and the nth working day from two dates

Exit status: 0 without a difference, 1 with one.
"""

import argparse
import ast
import gettext
import multiprocessing
import os
import struct
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import holidays
import holidays.holiday_base

STEPS = (-300, -1, 0, 1, 25, 300)

# Codes the original accepts with a deprecation warning, because the place got another code or is
# a country of its own there. The library leaves them out.
DEPRECATED = {
    "DE": {"BYP"},
    "FR": {"Alsace-Moselle", "GES", "Métropole", "Saint-Barthélémy"},
    "GB": {"UK"},
    "NO": {"30", "38", "54"},
    "NZ": {"New Plymouth", "STC", "WTL", "Westland"},
    "PT": {"Ext"},
    "US": {"FM", "MH", "PW"},
}


# --- Locale files ---


def read_po(path):
    """The translations of a .po file. Like msgfmt, it skips fuzzy and empty entries."""
    entries, entry, field, fuzzy = {}, {}, None, False

    def close():
        if entry.get("msgstr") and not fuzzy:
            entries[entry["msgid"]] = entry["msgstr"]

    for line in [*path.read_text(encoding="utf-8").splitlines(), ""]:
        if line.startswith("#,"):
            fuzzy = "fuzzy" in line
        elif line.startswith("#"):
            continue
        elif not line.strip():
            close()
            entry, field, fuzzy = {}, None, False
        elif line.startswith('"'):
            entry[field] += ast.literal_eval(line)
        else:
            field, text = line.split(" ", 1)
            entry[field] = ast.literal_eval(text)
    return entries


def write_mo(path, entries):
    """Writes the format that `gettext` reads."""
    pairs = [(key.encode(), value.encode()) for key, value in sorted(entries.items())]
    start = 28 + 16 * len(pairs)
    index, data = ([], []), b""
    for side in (0, 1):
        for pair in pairs:
            index[side].append(struct.pack("<II", len(pair[side]), start + len(data)))
            data += pair[side] + b"\0"
    header = struct.pack("<7I", 0x950412DE, 0, len(pairs), 28, 28 + 8 * len(pairs), 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + b"".join(index[0]) + b"".join(index[1]) + data)


def use_translations(directory, codes):
    """The source tree of the original has .po files only, so build the .mo files it needs."""
    source = Path(holidays.__file__).parent / "locale"
    for code in codes:
        for path in source.glob(f"*/LC_MESSAGES/{code}.po"):
            write_mo(directory / path.relative_to(source).with_suffix(".mo"), read_po(path))

    def translation(domain, localedir=None, **options):
        return gettext.translation(domain, localedir=str(directory), **options)

    holidays.holiday_base.translation = translation


# --- The original, in the lines of the program ---


def subdivisions(code):
    country = getattr(holidays, code)
    return [s for s in country.subdivisions if s not in DEPRECATED.get(code, ())]


def original_places(codes):
    for code in codes:
        country = getattr(holidays, code)
        aliases = {}
        for alias, part in country.subdivisions_aliases.items():
            aliases.setdefault(part, []).append(alias)
        yield f"{code}|{country.start_year}||"
        for part in subdivisions(code):
            yield f"{code}|{country.start_year}|{part}|{';'.join(aliases.get(part, []))}"


def original_days(code, place, first, last):
    for observed in (True, False):
        for tag, language in (("local", None), ("en", "en_US")):
            days = holidays.country_holidays(
                code, subdiv=place or None, years=range(first, last + 1), observed=observed, language=language
            )
            for day in sorted(days):
                yield f"{code}|{place}|{observed:d}|{tag}|{day}|{days[day]}"


def original_work(code, place, first, last):
    for observed in (True, False):
        # The original learns of worked weekends when it fills a year, so fill the years around too.
        days = holidays.country_holidays(
            code, subdiv=place or None, years=range(first - 2, last + 3), observed=observed
        )
        for year in range(first, last + 1):
            start = date(year, 1, 1)
            counts = "".join(
                str(days.get_working_days_count(start + timedelta(n), start + timedelta(n + 4)))
                for n in range(0, 365, 5)
            )
            nth = [str(days.get_nth_working_day(date(year, m, 1), n)) for m in (1, 7) for n in STEPS]
            yield "|".join([code, place, f"{observed:d}", str(year), counts, *nth])


# --- Comparing ---


def run(program, *arguments):
    result = subprocess.run([program, *map(str, arguments)], capture_output=True, check=True)
    return result.stdout.decode("utf-8").splitlines()


def differences(ours, theirs):
    """The lines of one side only, sorted so that two versions of a line stand together."""
    left, right = set(ours), set(theirs)
    if len(left) != len(ours) or len(right) != len(theirs):
        yield "?", "a line was printed twice"
    yield from sorted([(line, "-") for line in left - right] + [(line, "+") for line in right - left])


def original_lines(kind, code, place, first, last, cache):
    """The original is slow, so `--cache` keeps its lines in files."""
    path = Path(cache) / f"{kind}-{first}-{last}-{code}-{place}.txt" if cache else None
    if path and path.exists():
        return path.read_text(encoding="utf-8").splitlines()
    original = original_days if kind == "days" else original_work
    lines = list(original(code, place, first, last))
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(f".{os.getpid()}")
        part.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
        part.replace(path)
    return lines


def compare(job):
    kind, program, code, place, first, last, cache = job
    prefix = f"{code}|{place}|"
    ours = [line for line in run(program, kind, first, last, code) if line.startswith(prefix)]
    theirs = original_lines(kind, code, place, first, last, cache)
    return kind, code, len(theirs), list(differences(ours, theirs))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("codes", nargs="*", metavar="CODE", help="countries (default: all)")
    parser.add_argument("--from", dest="first", type=int, default=1900, metavar="YEAR")
    parser.add_argument("--to", dest="last", type=int, default=2100, metavar="YEAR")
    parser.add_argument("--program", help="a built program; without it, `blood build` makes one")
    parser.add_argument("--no-work", action="store_true", help="skip the working days, the slow part")
    parser.add_argument("--cache", metavar="DIR", help="keep the lines of the original there for the next run")
    parser.add_argument("--show", type=int, default=20, metavar="N", help="differences per country to print")
    options = parser.parse_args()

    began = time.monotonic()
    with tempfile.TemporaryDirectory() as directory:
        program = options.program or f"{directory}/holidays-compare"
        if not options.program:
            root = Path(__file__).resolve().parent
            subprocess.run(["blood", "build", "holidays_compare.main", "-o", program], cwd=root, check=True)
        places = run(program, "places")
        codes = options.codes or list(dict.fromkeys(line.split("|")[0] for line in places))
        use_translations(Path(directory) / "locale", codes)

        places = [line for line in places if line.split("|")[0] in codes]
        results = [("places", "all", len(places), list(differences(places, list(original_places(codes)))))]
        kinds = ["days"] if options.no_work else ["days", "work"]
        jobs = [
            (kind, program, code, place, options.first, options.last, options.cache)
            for kind in kinds
            for code in codes
            for place in ["", *subdivisions(code)]
        ]
        with multiprocessing.get_context("fork").Pool(os.cpu_count()) as pool:
            results += pool.imap(compare, jobs, chunksize=1)

    totals, found = {}, {}
    for kind, code, lines, different in results:
        totals[kind] = totals.get(kind, 0) + lines
        found.setdefault((code, kind), []).extend(different)
    for (code, kind), different in found.items():
        if different:
            print(f"{code} {kind}: {len(different)} lines differ (- this library, + the original)")
            for line, side in different[: options.show]:
                print(f"  {side} {line}")
    count = sum(map(len, found.values()))
    seen = ", ".join(f"{lines} lines of {kind}" for kind, lines in totals.items())
    print(f"{len(codes)} countries, {options.first} to {options.last}: compared {seen}")
    print(f"{count} lines differ" if count else "no difference")
    print(f"{time.monotonic() - began:.0f} s", file=sys.stderr)
    return 1 if count else 0


if __name__ == "__main__":
    sys.exit(main())
