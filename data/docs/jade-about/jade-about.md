The JADE experiment was one of the experiments located at the PETRA e+e-
 storage ring at DESY in Hamburg, Germany.  Its scientific
programme aimed at answering a series of fundamental questions such as:

*   What is the dynamics of the strong interaction that binds quarks inside ordinary matter?

You can find more information on the JADE detector and physics on the [JADE website](https://wwwjade.mpp.mpg.de/)

## About JADE History
The JADE experiment was one of the experiments located at the PETRA e+e-
 storage ring at DESY in Hamburg, Germany. The experiment took data
 between 1979 and 1986 in the center-of-mass range between 14 and 45GeV.
 Since 1997 a group at the University of Aachen, now located at the MPI
 in Munich, started to re-analyze the data taken during that time period.
 New theoretical calculations developed during and after the running of
 the LEP experiments are applied to the data taken between 14 and 45GeV.
 This allows a unique access to data at that energy range.

## About JADE Data

The following are provided through this portal:

*   Primary datasets

    *   The available [primary JADE datasets](/record/26999) contain all
    events recorded by JADE. The data are the archived JADE data tapes in the
    `FPACK` format.

*   Software tools

    *   The [JADE software](/docs/jade-software), maintained in the
    [JADE GitHub repository](https://github.com/andriish/JADE), and official
    containers with the complete JADE software environment
    (see [Getting Started with JADE Open Data](/docs/jade-getting-started)).
    *   A test suite and [analysis examples](/docs/jade-getting-started#examples)
    that read the primary datasets, reconstruct the events and analyse them with
    Fortran or ROOT programs. The sources of the examples can be adapted and
    recompiled by the user to look at different features of JADE data. This
    requires a minimal understanding of the usage of the JADE software.
    *   Tools to simulate the response of the JADE detector to events produced
    by modern Monte Carlo event generators
    (see [Understanding JADE MC generation](/docs/jade-mc-generation)).
    *   The [JADE computing notes](/search?q=%22Computing%20Note%22&f=experiment%3AJADE)
    with the documentation of the original software.
    *   A legacy [Virtual Machine (VM)](/docs/jade-virtual-machine) image with
    an older version of the JADE software environment.

## Primary Datasets formats

The primary datasets are in the `FPACK` format of the archived JADE data tapes.
They are converted with the `fptobos` utility into the `BOS` format and processed
with the JADE [reconstruction program](/docs/jade-software#programs) `superv`.

*   The reconstructed BOS files contain lists of reconstructed
tracks/particles and global event properties, i.e. the
information that is needed for the analysis:

    *   All the high-level physics objects (such as muons, electrons, etc.);
    *   Tracks with associated hits, calorimetric clusters with associated
     hits, vertices;
    *   Information about event selection (triggers), data needed for
    further selection and identification criteria for the physics objects.
*   A BOS file is not the final event interpretation with a simple list
of particles, but just its best current understanding that takes into
account several parameters.
*   For physics analyses the events are usually further processed into
ntuples with physics observables (HBOOK or ROOT format).

## Disclaimer

*   The open data are released under the [Creative Commons CC0 waiver](http://creativecommons.org/publicdomain/zero/1.0/).
*   Neither JADE nor CERN endorse any works, scientific or otherwise, produced using these data.
*   All released data samples will have a unique DOI that you are requested to cite in any applications or publications.
*   The primary datasets are complex and selection criteria need to be applied in order to analyse them,
    requiring some understanding of particle physics and detector functioning. The data cannot be viewed in simple data tables for spreadsheet-based analyses.
