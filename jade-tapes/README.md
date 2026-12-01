# JADE tape scan

Database and tools used to scan the JADE tapes (`JADnnn/fileNNN`, FPACK format)
and to build the JADE dataset records in `data/records/`.

- `jade_tapes.sqlite`: scan results for all 2863 files of record 26999
  (tables `files`, `runs`, `tapes`, `selections`).
- `fpdate.f`: `test/src/fpinfo.f` of the JADE software
  (https://github.com/andriish/JADE) with per-run date ranges added; prints
  `RUNTAB run events Ebeam Ecm dmin dmax`.
- `build_fpdate.sh [JADE source dir] [JADE build dir]`: builds `fpdate` with the
  flags and libraries of the JADE `fpinfo` build.
- `scan.sh <tapes dir> <fpdate> <result dir> <jobs>`: runs `fpdate` over all tape
  files in parallel, one `<tape>_<file>.done` file per tape file; restartable.
- `../scripts/create_jade_dataset_records.py`: fills the database
  (`fetch-files`, `scan` or `import-scan`), classifies the tapes (`classify`),
  prints a summary (`summary`) and writes the records (`records`).
- `viz/extract.py <db> <out dir>`: writes `summary.json` and `runs.json` for
  `viz/jade-runs.html`, a page with the run coverage, overlaps and energies.

Typical use:

    ./build_fpdate.sh ~/Projects/JADE
    ./scan.sh /path/to/jadetapes ./fpdate res 12
    P="python3 ../scripts/create_jade_dataset_records.py --db jade_tapes.sqlite"
    $P fetch-files
    $P import-scan --scan-dir res --program fpdate
    $P classify
    $P summary
    $P records --output-dir ../data/records

Three files could not be read: JAD151/file004 (fpdate crash), JAD162/file001
(hangs after 128 kB), JAD174/file006 (no HEAD bank).
