#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# This file is part of CERN Open Data Portal.
# Copyright (C) 2026 CERN.
#
# CERN Open Data Portal is free software; you can redistribute it
# and/or modify it under the terms of the GNU General Public License as
# published by the Free Software Foundation; either version 2 of the
# License, or (at your option) any later version.
#
# CERN Open Data Portal is distributed in the hope that it will be
# useful, but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with CERN Open Data Portal; if not, write to the
# Free Software Foundation, Inc., 59 Temple Place, Suite 330, Boston,
# MA 02111-1307, USA.

"""Create the JADE dataset records from a scan of the JADE data tapes.

All information on the tapes is kept in an SQLite database (``--db``):

* ``files``: one row per published tape file: tape, file, uri, size,
  checksum, the scan status and the raw output of fpinfo, and the quantities
  derived from it (events, runs, energies, dates, year, kind);
* ``runs``: one row per run of a tape file: run number, events, mean beam
  and centre-of-mass energies, first and last date;
* ``tapes``: one row per tape: the numbers of files, runs and events, the
  median number of events per run, the kind and the selection;
* ``selections``: the definition of the selections: the tapes of collision
  data are put into selections by the median number of events per run.

The workflow is::

    S=scripts/create_jade_dataset_records.py
    # the published tape files (uri, size, checksum) from the record 26999
    $S --db jade_tapes.sqlite fetch-files
    # the runs of every tape file, with fpinfo of the JADE software
    $S --db jade_tapes.sqlite scan --tapes <jadetapes> --fpinfo <fpinfo> --jobs 12
    # the derived quantities and the selections of the tapes
    $S --db jade_tapes.sqlite classify --thresholds 3000,300,50
    # the overview of the tapes and the records
    $S --db jade_tapes.sqlite summary
    $S --db jade_tapes.sqlite records

The scan can be interrupted and resumed, the files already scanned are
skipped.  ``fpinfo`` is the program ``test/src/fpinfo.f`` of the JADE
software (https://github.com/andriish/JADE), extended to print a line::

    RUNTAB  run  events  Ebeam/GeV  Ecm/GeV  first_date  last_date

for every run (dates as YYYYMMDD from the HEAD bank).  Results of an
external scan (files ``<tape>_<file>.done`` with these lines and a line
``rc=<exit code>``) can be loaded with ``import-scan``.

The tape files are classified with the HEAD bank information:

* files whose runs all have run number 0 are Monte Carlo (the date in the
  HEAD bank is the date given to the simulation, usually that of the
  simulated detector configuration, sometimes later);
* other files are collision data.  The same runs can be on several tapes,
  which contain different selections of the events; the tapes are put into
  the selections 1, 2, ... by their median number of events per run
  (``classify --thresholds``, the selection 1 has the most events per run).

Records (one file ``jade-datasets-<year>.json`` per year, the year of a tape
file is that of the majority of its events):

* collision data: one record per selection and year,
  recid 27000 + 100 * selection + yy;
* simulated data: one record per year, recid 27000 + yy;
* tape files not scanned yet or not readable: a placeholder record, recid
  27999 (``jade-datasets-unclassified.json``).
"""

import collections
import concurrent.futures
import datetime
import glob
import json
import os
import sqlite3
import statistics
import subprocess
import urllib.request

import click

RECID_BASE = 27000
RECID_UNCLASSIFIED = 27999
DATE_PUBLISHED = "2026"
API_URL = "https://opendata.cern.ch/api/records/26999"
VALID_YEARS = (1978, 1990)
MIN_ECM = 5.0

COMMON = {
    "accelerator": "DESY-PETRA",
    "collaboration": {"name": "JADE collaboration", "recid": "26050"},
    "collections": ["JADE-Primary-Datasets"],
    "date_published": DATE_PUBLISHED,
    "doi": "",
    "experiment": ["JADE"],
    "keywords": ["e+e- physics"],
    "license": {"attribution": "CC0-1.0"},
    "publisher": "CERN Open Data Portal",
}

USAGE = {
    "description": "The data are stored in the FPACK format of the JADE data tapes. "
    "They can be converted into the BOS format with the fptobos utility and "
    "reconstructed and analysed with the JADE software, available in containers. "
    "See the links below for instructions.",
    "links": [
        {
            "description": "Getting started with JADE open data",
            "url": "/docs/jade-getting-started",
        },
        {"description": "Understanding JADE software", "url": "/docs/jade-software"},
        {
            "description": "Understanding JADE MC generation",
            "url": "/docs/jade-mc-generation",
        },
    ],
}

TRIGGER = (
    "<p>The events from the e+e- collisions were filtered by three trigger levels. "
    "The first relied on analog signals from scintillators and lead glass counters "
    "and filtered based on energy sums. The second level relied on the tracking "
    "chamber only accepted certain paths, while the third level was based on "
    "signals from the muon system.</p>"
)

SCAN_NOTE = (
    "<p>The numbers of events, the run numbers, the dates and the centre-of-mass "
    "energies were obtained from the HEAD banks of the events with the fpinfo "
    "utility of the JADE software.</p>"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    tape TEXT NOT NULL,
    file TEXT NOT NULL,
    uri TEXT NOT NULL,
    size INTEGER NOT NULL,
    checksum TEXT NOT NULL,
    scanned INTEGER NOT NULL DEFAULT 0,  -- 1: scanned and readable
    rc INTEGER,                -- exit code of fpinfo
    scan_time TEXT,            -- time of the scan (UTC)
    scan_program TEXT,         -- fpinfo used for the scan
    scan_output TEXT,          -- the RUNTAB lines of fpinfo
    nevents INTEGER,           -- events with the bank HEAD
    nruns INTEGER,
    run_min INTEGER,
    run_max INTEGER,
    ecm_min REAL,              -- range of the mean CM energies of the runs, GeV
    ecm_max REAL,              --   (runs with Ecm >= MIN_ECM)
    date_min INTEGER,          -- range of the dates, YYYYMMDD
    date_max INTEGER,          --   (runs with a year in VALID_YEARS)
    year INTEGER,              -- year of the majority of the events
    nevents_bad_date INTEGER,  -- events in runs with a date outside VALID_YEARS
    nevents_low_ecm INTEGER,   -- events in runs with Ecm < MIN_ECM
    median_events_per_run REAL,
    kind TEXT,                 -- collision, simulated
    PRIMARY KEY (tape, file)
);
CREATE TABLE IF NOT EXISTS runs (
    tape TEXT NOT NULL,
    file TEXT NOT NULL,
    run INTEGER NOT NULL,
    events INTEGER NOT NULL,
    ebeam REAL NOT NULL,    -- mean beam energy, GeV
    ecm REAL NOT NULL,      -- mean centre-of-mass energy, GeV
    dmin INTEGER NOT NULL,  -- first date, YYYYMMDD
    dmax INTEGER NOT NULL,  -- last date, YYYYMMDD
    PRIMARY KEY (tape, file, run),
    FOREIGN KEY (tape, file) REFERENCES files (tape, file)
);
CREATE TABLE IF NOT EXISTS tapes (
    tape TEXT PRIMARY KEY,
    nfiles INTEGER,
    nfiles_scanned INTEGER,
    nruns INTEGER,          -- distinct runs
    nevents INTEGER,
    run_min INTEGER,
    run_max INTEGER,
    year_min INTEGER,
    year_max INTEGER,
    median_events_per_run REAL,
    kind TEXT,              -- collision, simulated, mixed, unscanned
    selection INTEGER       -- for collision data, see the table selections
);
CREATE TABLE IF NOT EXISTS selections (
    selection INTEGER PRIMARY KEY,
    label TEXT NOT NULL,
    min_median REAL,        -- median events per run of the tapes, inclusive
    max_median REAL         -- exclusive, NULL: no upper limit
);
"""


def tape_file(uri):
    """Return ``JADnnn/fileNNN`` of an EOS URI."""
    return "/".join(uri.split("/")[-2:])


def parse_scan(text):
    """Parse the output of fpinfo; return (runs, exit code)."""
    runs = []
    rc = None
    for line in text.splitlines():
        words = line.split()
        if words and words[0] == "RUNTAB" and len(words) == 7 and words[1].isdigit():
            runs.append(
                {
                    "run": int(words[1]),
                    "events": int(words[2]),
                    "ebeam": float(words[3]),
                    "ecm": float(words[4]),
                    "dmin": int(words[5]),
                    "dmax": int(words[6]),
                }
            )
        elif line.startswith("rc="):
            rc = int(line.strip()[3:])
    return runs, rc


def valid_year(d):
    """Return True if the date YYYYMMDD has a plausible year."""
    return VALID_YEARS[0] <= d // 10000 <= VALID_YEARS[1]


def connect(db):
    """Open the database and create the tables."""
    con = sqlite3.connect(db)
    con.executescript(SCHEMA)
    return con


def file_stats(runs):
    """Return the quantities derived from the runs of a tape file."""
    good_dates = [r for r in runs if valid_year(r["dmin"])]
    good_ecm = [r for r in runs if r["ecm"] >= MIN_ECM]
    per_year = collections.Counter()
    for r in good_dates:
        per_year[r["dmin"] // 10000] += r["events"]
    return {
        "nevents": sum(r["events"] for r in runs),
        "nruns": len({r["run"] for r in runs}),
        "run_min": min(r["run"] for r in runs),
        "run_max": max(r["run"] for r in runs),
        "ecm_min": min((r["ecm"] for r in good_ecm), default=None),
        "ecm_max": max((r["ecm"] for r in good_ecm), default=None),
        "date_min": min((r["dmin"] for r in good_dates), default=None),
        "date_max": max((r["dmax"] for r in good_dates), default=None),
        "year": per_year.most_common(1)[0][0] if per_year else None,
        "nevents_bad_date": sum(r["events"] for r in runs if not valid_year(r["dmin"])),
        "nevents_low_ecm": sum(r["events"] for r in runs if r["ecm"] < MIN_ECM),
        "median_events_per_run": statistics.median(r["events"] for r in runs),
        "kind": "simulated" if all(r["run"] == 0 for r in runs) else "collision",
    }


def store_scan(con, tape, name, runs, rc, output, program):
    """Store the scan result of one tape file."""
    con.execute("DELETE FROM runs WHERE tape=? AND file=?", (tape, name))
    con.executemany(
        "INSERT INTO runs VALUES (?,?,?,?,?,?,?,?)",
        [
            (
                tape,
                name,
                r["run"],
                r["events"],
                r["ebeam"],
                r["ecm"],
                r["dmin"],
                r["dmax"],
            )
            for r in runs
        ],
    )
    stats = file_stats(runs) if runs else {}
    columns = [
        "nevents",
        "nruns",
        "run_min",
        "run_max",
        "ecm_min",
        "ecm_max",
        "date_min",
        "date_max",
        "year",
        "nevents_bad_date",
        "nevents_low_ecm",
        "median_events_per_run",
        "kind",
    ]
    con.execute(
        "UPDATE files SET scanned=?, rc=?, scan_time=?, scan_program=?, "
        "scan_output=?, "
        + ", ".join("%s=?" % c for c in columns)
        + " WHERE tape=? AND file=?",
        [
            1 if runs else 0,
            rc,
            datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            program,
            output,
        ]
        + [stats.get(c) for c in columns]
        + [tape, name],
    )


@click.group()
@click.option(
    "--db",
    default="jade_tapes.sqlite",
    show_default=True,
    type=click.Path(dir_okay=False),
    help="SQLite database with the information on the tapes.",
)
@click.pass_context
def cli(ctx, db):
    """Create the JADE dataset records from a scan of the JADE data tapes."""
    ctx.obj = connect(db)


@cli.command("fetch-files")
@click.option("--url", default=API_URL, show_default=True, help="Record API URL.")
@click.pass_obj
def fetch_files(con, url):
    """Store the published tape files (uri, size, checksum)."""
    with urllib.request.urlopen(url) as response:
        metadata = json.load(response)["metadata"]
    n = 0
    for index in metadata["_file_indices"]:
        for f in index["files"]:
            tape, name = tape_file(f["uri"]).split("/")
            con.execute(
                "INSERT INTO files (tape, file, uri, size, checksum) VALUES (?,?,?,?,?) "
                "ON CONFLICT (tape, file) DO UPDATE SET uri=excluded.uri, "
                "size=excluded.size, checksum=excluded.checksum",
                (tape, name, f["uri"], f["size"], f["checksum"]),
            )
            n += 1
    con.commit()
    click.echo("%d files" % n)


def run_fpinfo(fpinfo, path):
    """Run fpinfo on one tape file; return (RUNTAB lines, exit code)."""
    env = dict(os.environ, GFORTRAN_CONVERT_UNIT="native", F_UFMTENDIAN="")
    env["FORT_CONVERT_UNIT"] = "native"
    p = subprocess.run(
        [fpinfo, path],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
    )
    text = "\n".join(
        line
        for line in p.stdout.decode("latin-1").splitlines()
        if line.startswith("RUNTAB")
    )
    return text, p.returncode


@cli.command()
@click.option(
    "--tapes",
    required=True,
    type=click.Path(exists=True, file_okay=False),
    help="Directory with the tapes JADnnn/fileNNN.",
)
@click.option(
    "--fpinfo", required=True, type=click.Path(exists=True), help="fpinfo program."
)
@click.option("--jobs", default=4, show_default=True, help="Parallel jobs.")
@click.option("--rescan", is_flag=True, help="Scan also the files already scanned.")
@click.option("--limit", default=0, help="Scan at most this number of files.")
@click.pass_obj
def scan(con, tapes, fpinfo, jobs, rescan, limit):
    """Scan the tape files with fpinfo."""
    query = "SELECT tape, file FROM files"
    if not rescan:
        query += " WHERE scanned=0"
    todo = con.execute(query + " ORDER BY tape, file").fetchall()
    if limit:
        todo = todo[:limit]
    fpinfo = os.path.abspath(fpinfo)
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        futures = {
            pool.submit(run_fpinfo, fpinfo, os.path.join(tapes, t, f)): (t, f)
            for t, f in todo
        }
        for i, future in enumerate(concurrent.futures.as_completed(futures), 1):
            tape, name = futures[future]
            text, rc = future.result()
            runs, _ = parse_scan(text)
            store_scan(con, tape, name, runs, rc, text, fpinfo)
            con.commit()
            click.echo(
                "%d/%d %s/%s: %d runs, exit code %d"
                % (i, len(todo), tape, name, len(runs), rc)
            )


@cli.command("import-scan")
@click.option(
    "--scan-dir",
    required=True,
    type=click.Path(exists=True, file_okay=False),
    help="Directory with the <tape>_<file>.done scan results.",
)
@click.option("--program", default="fpinfo", help="Name of the scan program.")
@click.pass_obj
def import_scan(con, scan_dir, program):
    """Load the results of an external scan."""
    n = 0
    for tape, name in con.execute("SELECT tape, file FROM files").fetchall():
        path = os.path.join(scan_dir, "%s_%s.done" % (tape, name))
        if os.path.exists(path):
            with open(path) as f:
                text = f.read()
            runs, rc = parse_scan(text)
            output = "\n".join(
                line for line in text.splitlines() if line.startswith("RUNTAB")
            )
            store_scan(con, tape, name, runs, rc, output, program)
            n += 1
    con.commit()
    click.echo("%d scan results loaded" % n)


@cli.command()
@click.option(
    "--thresholds",
    default=None,
    help="Decreasing medians of the events per run that separate the "
    "selections, e.g. 3000,300,50 (default: keep the stored selections).",
)
@click.pass_obj
def classify(con, thresholds):
    """Fill the table tapes and assign the selections."""
    if thresholds:
        limits = [float(t) for t in thresholds.split(",")]
        if limits != sorted(limits, reverse=True):
            raise click.BadParameter("the thresholds must decrease")
        con.execute("DELETE FROM selections")
        upper = [None] + limits
        lower = limits + [0.0]
        for i, (lo, hi) in enumerate(zip(lower, upper), 1):
            con.execute(
                "INSERT INTO selections VALUES (?,?,?,?)",
                (i, "Selection %d" % i, lo, hi),
            )
    selections = con.execute(
        "SELECT selection, min_median, max_median FROM selections"
    ).fetchall()
    if not selections:
        raise click.UsageError("no selections defined, use --thresholds")

    # recompute the derived quantities of the files from the stored runs
    runs_of = collections.defaultdict(list)
    for row in con.execute(
        "SELECT tape, file, run, events, ebeam, ecm, dmin, dmax FROM runs"
    ):
        runs_of[row[:2]].append(
            dict(zip(("run", "events", "ebeam", "ecm", "dmin", "dmax"), row[2:]))
        )
    for (tape, name), runs in runs_of.items():
        stats = file_stats(runs)
        con.execute(
            "UPDATE files SET "
            + ", ".join("%s=?" % c for c in stats)
            + " WHERE tape=? AND file=?",
            list(stats.values()) + [tape, name],
        )

    con.execute("DELETE FROM tapes")
    for (tape,) in con.execute("SELECT DISTINCT tape FROM files").fetchall():
        nfiles, nscanned = con.execute(
            "SELECT count(*), sum(scanned) FROM files WHERE tape=?", (tape,)
        ).fetchone()
        kinds = {
            k
            for (k,) in con.execute(
                "SELECT DISTINCT kind FROM files WHERE tape=? AND scanned=1", (tape,)
            )
        }
        runs = [r for (t, _), rs in runs_of.items() if t == tape for r in rs]
        if not runs:
            con.execute(
                "INSERT INTO tapes (tape, nfiles, nfiles_scanned, kind) "
                "VALUES (?,?,?,?)",
                (tape, nfiles, nscanned or 0, "unscanned"),
            )
            continue
        kind = kinds.pop() if len(kinds) == 1 else "mixed"
        data_runs = [r for r in runs if r["run"] != 0] or runs
        median = statistics.median(r["events"] for r in data_runs)
        years = [r["dmin"] // 10000 for r in data_runs if valid_year(r["dmin"])]
        selection = None
        if kind in ("collision", "mixed"):
            for sel, lo, hi in selections:
                if median >= lo and (hi is None or median < hi):
                    selection = sel
        con.execute(
            "INSERT INTO tapes VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                tape,
                nfiles,
                nscanned,
                len({r["run"] for r in data_runs}),
                sum(r["events"] for r in runs),
                min(r["run"] for r in data_runs),
                max(r["run"] for r in data_runs),
                min(years, default=None),
                max(years, default=None),
                median,
                kind,
                selection,
            ),
        )
    con.commit()
    for kind, sel, n, ev in con.execute(
        "SELECT kind, selection, count(*), sum(nevents) FROM tapes "
        "GROUP BY kind, selection ORDER BY kind, selection"
    ):
        click.echo("%-10s selection %-4s %4d tapes %10s events" % (kind, sel, n, ev))


@cli.command()
@click.pass_obj
def summary(con):
    """Print the table of the tapes."""
    click.echo(
        "tape    files scanned  runs     events  run range      years      "
        "median/run kind       sel"
    )
    for row in con.execute("SELECT * FROM tapes ORDER BY tape"):
        tape, nf, ns, nr, ne, r0, r1, y0, y1, med, kind, sel = row
        click.echo(
            "%-7s %5s %7s %5s %10s  %-14s %-10s %10s %-10s %s"
            % (
                tape,
                nf,
                ns,
                nr if nr is not None else "",
                ne if ne is not None else "",
                "%s-%s" % (r0, r1) if r0 is not None else "",
                "%s-%s" % (y0, y1) if y0 is not None else "",
                "%.0f" % med if med is not None else "",
                kind,
                sel if sel is not None else "",
            )
        )


def fmt_date(d):
    """Format a date given as the integer YYYYMMDD."""
    return "%04d-%02d-%02d" % (d // 10000, d // 100 % 100, d % 100)


def fmt_energy_range(emin, emax):
    """Format a range of centre-of-mass energies."""
    if abs(emax - emin) < 0.05:
        return "%.1f GeV" % emin
    return "%.1f-%.1f GeV" % (emin, emax)


def energy_table(runs):
    """Return an HTML list of the events per centre-of-mass energy."""
    per_energy = collections.defaultdict(lambda: [0, set()])
    for r in runs:
        if r["ecm"] >= MIN_ECM:
            e = round(r["ecm"], 1)
            per_energy[e][0] += r["events"]
            per_energy[e][1].add(r["run"])
    items = []
    for e in sorted(per_energy):
        n, rs = per_energy[e]
        if rs == {0}:
            items.append("<li>%.1f GeV: %d events</li>" % (e, n))
        else:
            items.append(
                "<li>%.1f GeV: %d events in %d runs (%d-%d)</li>"
                % (e, n, len(rs), min(rs), max(rs))
            )
    return "<ul>" + "".join(items) + "</ul>"


def data_quality_note(runs):
    """Return a note on the events with implausible dates or energies."""
    bad_date = sum(r["events"] for r in runs if not valid_year(r["dmin"]))
    low_ecm = sum(r["events"] for r in runs if r["ecm"] < MIN_ECM)
    notes = []
    if bad_date:
        notes.append("%d events have an implausible date" % bad_date)
    if low_ecm:
        notes.append(
            "%d events have a centre-of-mass energy below %.0f GeV in the event "
            "header" % (low_ecm, MIN_ECM)
        )
    return "<p>%s.</p>" % "; ".join(notes).capitalize() if notes else ""


def make_record(recid, kind, year, selection, files, runs, tapes):
    """Make one record."""
    nevents = sum(r["events"] for r in runs)
    record = dict(COMMON)
    tape_list = "<p>Tapes: %s.</p>" % ", ".join(tapes)
    if kind == "unclassified":
        record["title"] = "JADE data, tapes not yet classified (placeholder)"
        record["abstract"] = {
            "description": "<p>Placeholder: JADE data tapes that are not yet "
            "classified into collision and simulated data. The numbers of events, "
            "the dates and the centre-of-mass energies will be filled in.</p>"
            + tape_list
        }
        record["collision_information"] = {"energy": "12-46.7 GeV", "type": "e+e-"}
        record["date_created"] = ["1979-1986"]
        record["methodology"] = {"description": TRIGGER}
        record["type"] = {"primary": "Dataset", "secondary": ["Collision"]}
    else:
        ecms = [r["ecm"] for r in runs if r["ecm"] >= MIN_ECM]
        dates = [r for r in runs if valid_year(r["dmin"])]
        dmin = min(r["dmin"] for r in dates)
        dmax = max(r["dmax"] for r in dates)
        record["collision_information"] = {
            "energy": fmt_energy_range(min(ecms), max(ecms)),
            "type": "e+e-",
        }
        record["date_created"] = [str(year)]
        if kind == "collision":
            sel_id, sel_label, lo, hi = selection
            nruns = len({r["run"] for r in runs})
            if hi is None:
                sel_text = "at least %.0f" % lo
            elif lo:
                sel_text = "%.0f to %.0f" % (lo, hi)
            else:
                sel_text = "fewer than %.0f" % hi
            record["title"] = "JADE collision data %d, %s" % (year, sel_label)
            record["abstract"] = {
                "description": "<p>e+e- collision data recorded by the JADE "
                "detector at the PETRA storage ring in %d, %s: %d events in %d "
                "runs, recorded between %s and %s.</p><p>Events per "
                "centre-of-mass energy:</p>%s"
                % (
                    year,
                    sel_label,
                    nevents,
                    nruns,
                    fmt_date(dmin),
                    fmt_date(dmax),
                    energy_table(runs),
                )
                + "<p>The JADE data tapes contain different selections of the "
                "events, so that the same runs can be contained in several "
                "selections. %s consists of the tapes with a median number of "
                "%s events per run.</p>" % (sel_label, sel_text)
                + data_quality_note(runs)
                + tape_list
            }
            record["methodology"] = {"description": TRIGGER + SCAN_NOTE}
            record["type"] = {"primary": "Dataset", "secondary": ["Collision"]}
        else:
            record["title"] = "JADE simulated data %d" % year
            record["abstract"] = {
                "description": "<p>Monte Carlo events simulated for the JADE "
                "detector, with the year %d in the event headers: %d events. "
                "The dates in the event headers are between %s and %s.</p>"
                "<p>Events per centre-of-mass energy (from the beam energy in the "
                "event headers):</p>%s"
                % (year, nevents, fmt_date(dmin), fmt_date(dmax), energy_table(runs))
                + data_quality_note(runs)
                + tape_list
            }
            record["methodology"] = {
                "description": "<p>The events were simulated with the JADE "
                "detector simulation program MCJADE and reconstructed with the "
                "JADE reconstruction program SUPERV. The events have the run "
                "number 0.</p>" + SCAN_NOTE
            }
            record["type"] = {"primary": "Dataset", "secondary": ["Simulated"]}
    record["distribution"] = {
        "formats": ["fpack"],
        "number_events": nevents,
        "number_files": len(files),
        "size": sum(f["size"] for f in files),
    }
    record["files"] = [
        {"checksum": f["checksum"], "size": f["size"], "uri": f["uri"]}
        for f in sorted(files, key=lambda f: f["uri"])
    ]
    record["recid"] = str(recid)
    record["usage"] = USAGE
    return record


@cli.command()
@click.option(
    "--output-dir",
    default="data/records",
    show_default=True,
    type=click.Path(exists=True, file_okay=False),
    help="Directory for the jade-datasets-*.json files.",
)
@click.pass_obj
def records(con, output_dir):
    """Write the dataset records; run classify before."""
    selections = {
        row[0]: row
        for row in con.execute(
            "SELECT selection, label, min_median, max_median FROM selections"
        )
    }
    tape_selection = dict(con.execute("SELECT tape, selection FROM tapes"))
    runs_of = collections.defaultdict(list)
    for row in con.execute(
        "SELECT tape, file, run, events, ebeam, ecm, dmin, dmax FROM runs"
    ):
        runs_of[row[:2]].append(
            dict(zip(("run", "events", "ebeam", "ecm", "dmin", "dmax"), row[2:]))
        )
    groups = collections.defaultdict(lambda: ([], [], set()))
    for tape, name, uri, size, checksum, scanned, kind, year in con.execute(
        "SELECT tape, file, uri, size, checksum, scanned, kind, year FROM files"
    ):
        runs = runs_of.get((tape, name), [])
        selection = tape_selection.get(tape)
        if not scanned or not runs or year is None:
            key = ("unclassified", 0, None)
        elif kind == "simulated":
            key = ("simulated", year, None)
        elif selection is None:
            key = ("unclassified", 0, None)
        else:
            key = ("collision", year, selection)
            runs = [r for r in runs if r["run"] != 0]
        group = groups[key]
        group[0].append({"uri": uri, "size": size, "checksum": checksum})
        group[1].extend(runs)
        group[2].add(tape)

    per_output = collections.defaultdict(list)
    for (kind, year, sel), (gfiles, gruns, gtapes) in sorted(
        groups.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2] or 0)
    ):
        if kind == "collision":
            recid = RECID_BASE + 100 * sel + year % 100
            out = "jade-datasets-%d.json" % year
        elif kind == "simulated":
            recid = RECID_BASE + year % 100
            out = "jade-datasets-%d.json" % year
        else:
            recid = RECID_UNCLASSIFIED
            out = "jade-datasets-unclassified.json"
        per_output[out].append(
            make_record(
                recid,
                kind,
                year,
                selections.get(sel),
                gfiles,
                gruns,
                sorted(gtapes),
            )
        )
        click.echo(
            "%-12s %4s sel %-4s recid %d: %4d files, %10d events"
            % (
                kind,
                year or "",
                sel or "",
                recid,
                len(gfiles),
                sum(r["events"] for r in gruns),
            )
        )

    for old in glob.glob(os.path.join(output_dir, "jade-datasets-*.json")):
        if os.path.basename(old) not in per_output:
            os.remove(old)
    for out, recs in per_output.items():
        recs.sort(key=lambda r: r["recid"])
        with open(os.path.join(output_dir, out), "w") as f:
            json.dump(recs, f, indent=2, sort_keys=True, ensure_ascii=False)
            f.write("\n")


if __name__ == "__main__":
    cli()
