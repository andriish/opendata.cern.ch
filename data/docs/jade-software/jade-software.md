1. [Understanding JADE software](#und)
2. [Content of the software repository](#content)
3. [Main programs](#programs)
4. [Data formats and endianness](#endian)
5. [Event display](#display)
6. [Porting JADE software to modern systems](#port)

## <a name="und">Understanding JADE software</a>

The JADE software is described in the [JADE computing notes](/search?q=%22Computing%20Note%22&f=experiment%3AJADE),
in particular in the JADE manual (note 103). It consists of approximately 50,000 lines of IBM Fortran 77 and
similar code. The software was last used in its original form on AIX 4.3 systems with the IBM Fortran
compiler and runtime, and depends on CERNLIB.

The software has been ported to modern Linux and macOS systems. It is maintained in the GitHub repository
[https://github.com/andriish/JADE](https://github.com/andriish/JADE), and can be used either in the official
containers or built natively, see [Getting Started with JADE Open Data](/docs/jade-getting-started).

## <a name="content">Content of the software repository</a>

The repository is one CMake project with the following parts:

* `jadesoft`: the JADE software itself. It contains the original sources (`src`, `main`, `job`, `util`),
  the sources from the 200x revisions (`src0`), the ported sources used for the build (`src2016`, `main2016`,
  `job2016`, `util2016`) and the calibration files (`cal`, and `cal2026` for little-endian hosts).
  `util2016/mcgen` contains the Monte Carlo generators used in the historic JADE productions
  (JETSET 6.3/7.4, PYTHIA 5.7, HERWIG 5.8/5.9, ARIADNE 4.08, COJETS 6.23).
* `fptobos`: the `fptobos` utility, which converts the archived JADE data tapes in the `FPACK` format
  into the `BOS` format readable by the JADE software, and the `unpjad` utility, which unpacks the tapes.
* `convert`: the `convert_hepmc_to_jade` utility, which converts Monte Carlo events from modern formats
  (HepMC2, HepMC3, ...) into the `CPROD` format accepted by the JADE detector simulation.
* `jtuple`: the analysis programs that were used to produce ntuples with QCD observables from the JADE data
  and Monte Carlo samples. The modern version writes the same ntuples in the ROOT format.
* `h2root`: a fixed copy of the ROOT `h2root` utility, installed as `jade_h2root`, which converts HBOOK
  ntuples into ROOT files also on 64-bit systems.
* `test`: the test suite, which is also a set of examples of the complete processing of data and simulated events.
* `examples`: self-contained example analyses that use the installed software through `find_package(JADE)`.
* `doc`: historic JADE documentation, including the scanned computing notes.

The installation provides `share/JADE/cmake/JADEConfig.cmake`, so that own analyses can be built against the
installed software with `find_package(JADE)`, which gives the imported targets `JADE::<name>` and the
compilers, flags and word size of the installation.

## <a name="programs">Main programs</a>

| Program | Purpose |
|---|---|
| `fptobos` | converts the archived `FPACK` data tapes to `BOS` files |
| `superv` | the reconstruction of real and simulated events (BOS → BOS) |
| `mcjade` | the simulation of the JADE detector response for generated events (`CPROD` → BOS) |
| `ze4v`, `jzread` | write and read the compressed event format (ZE4V) |
| `jtjob` | the production of HBOOK ntuples with physics observables |
| `jadez` | the interactive event display |
| `taklumi` | the luminosity per centre-of-mass energy range |
| `convert_hepmc_to_jade` | HepMC → `CPROD` conversion of generated events |
| `jade_h2root` | HBOOK → ROOT conversion of the ntuples |

The JADE programs read their steering cards from the standard input. Examples of the cards for all
programs can be found in the `test/cards` and `examples` directories of the repository.

## <a name="endian">Data formats and endianness</a>

The JADE data and calibration files were written on big-endian IBM machines. The byte order of the
Fortran unformatted I/O is selected per unit through the environment of the Fortran runtime, e.g. for gfortran

```
export GFORTRAN_CONVERT_UNIT='big_endian;native:2'
```

The equivalent settings for the Intel (`F_UFMTENDIAN`) and NVIDIA (`FORT_CONVERTn`) compilers are also supported.
The settings needed for every program can be found in `test/CMakeLists.txt`; the examples set them automatically
via the `jade_fortran_test` function of `JADEConfig.cmake`.

## <a name="display">Event display</a>

The interactive event display `jadez` is a command-line driven program. Its original PLOT-10 (Tektronix)
graphics calls are mapped onto CERNLIB HIGZ. The usage, the fixes made to the display and its tests are described
in [doc/EventDisplay.md](https://github.com/andriish/JADE/blob/master/doc/EventDisplay.md) of the repository.

## <a name="port">Porting JADE software to modern systems</a>

This section describes the porting of the JADE software to modern systems.
Please skip it if you are not interested in technical details.

The systems the software was last used on are no longer available, so the software was ported to modern platforms.
The main problems were:

1. compiler-specific Fortran features;
2. big/little endianness in the computations;
3. big/little endianness in the I/O;
4. the build system;
5. the availability of CERNLIB.

**Compiler-specific issues.** In many places the types of variables were changed from `LOGICAL` to `CHARACTER`
and from `INTEGER` to `CHARACTER`. Special symbols in the line continuation positions were replaced with a plus sign.
Hollerith constants written in the IBM form `'ABCD'` were replaced with `4HABCD`, and hexadecimal constants
written as `Z1000` with `Z'1000'`; both forms are also accepted by the IBM compilers. The routine `hfix`,
missing in gfortran, was added. The code is compiled with the GNU compilers and was also tested with the
Intel oneAPI and NVIDIA HPC SDK compilers.

**Endianness.** Many routines of the software access the half-words and bytes of 32-bit words through
`EQUIVALENCE` statements, which only gives the right result on big-endian machines. These places were
rewritten to work in the byte order of the host. The I/O endianness is handled by the Fortran runtime,
see [above](#endian).

**Build system.** CMake, which has first class Fortran support with dependency tracking, replaces the
original Korn shell scripts. The `jadeinstall.sh` script is a thin wrapper around the CMake build.

**CERNLIB.** The software uses the CERNLIB packages packlib, kernlib, mathlib and HIGZ. Recent CERNLIB
releases (2022 and newer) work on both 32-bit and 64-bit systems; packages are provided in the official containers,
for CentOS Stream via the COPR repository `averbyts/JADE`, and for macOS via Homebrew recipes in the repository.

**Bugs found.** While porting, several bugs were found and fixed. For example, the reconstruction software
packages were linked to the CERNLIB routines `zbug` and `z` instead of the routines of the JADE software with the same names.
As a result the calibration of part of the detector was disabled. This bug had no influence on the results
produced previously, which used the data reconstructed with the original software, and it does not affect Monte Carlo.
