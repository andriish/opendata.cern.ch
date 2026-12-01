Learn how to install the JADE software and have a first look at JADE events:

1. ["How do I start with the JADE software?"](#start)
2. ["Running the JADE software in a container"](#container)
3. ["Testing the installed software"](#test)
4. ["Analysing JADE data: the examples"](#examples)
5. ["Building the JADE software natively"](#native)

## <a name="start">"How do I start with the JADE software?"</a>

The JADE software is maintained in the GitHub repository
[https://github.com/andriish/JADE](https://github.com/andriish/JADE). The easiest way
to use it is inside one of the official containers, which contain all the
dependencies (CERNLIB, ROOT, HepMC3, Pythia8, LAPACK, X11/Motif, ...). The containers
can be run with Docker, Podman or Apptainer. The list of available images can be found
[here](https://github.com/andriish?tab=packages&repo_name=JADE).

| Image | Platform | Build |
|---|---|---|
| `ghcr.io/andriish/fedora45x86_64i686_gnu` | x86_64 | 32-bit (`--bits=32`), the best tested configuration |
| `ghcr.io/andriish/fedora45x86_64_gnu` | x86_64 | 64-bit (`--bits=64`) |
| `ghcr.io/andriish/fedora45aarch64_gnu` | aarch64 (e.g. Apple Silicon) | 64-bit (`--bits=64`) |

Both 32-bit and 64-bit builds pass all the tests. 32-bit builds are only possible on x86 hosts.

## <a name="container">"Running the JADE software in a container"</a>

1. Install Docker (on macOS use [Docker Desktop](https://www.docker.com/products/docker-desktop/)), Podman or Apptainer.
2. Clone the repository and enter it:
   ```
   git clone https://github.com/andriish/JADE
   cd JADE
   ```
3. Start the container and attach to it. The `-v` option mounts the current directory (the cloned repository) to `/home` inside the container:
   ```
   docker run -dit --name jade_soft -v $(pwd):/home ghcr.io/andriish/fedora45x86_64i686_gnu
   docker attach jade_soft
   ```
   On Apple Silicon hosts there are two options:
   * native and fast, 64-bit only: use the image `ghcr.io/andriish/fedora45aarch64_gnu`;
   * emulated `x86_64`, slow, but supports 32-bit builds: add `--platform linux/amd64` to the `docker run` command and use the image `ghcr.io/andriish/fedora45x86_64i686_gnu`.
4. Inside the container, go to the repository and build and install the software:
   ```
   cd /home
   sh jadeinstall.sh --bits=32
   ```
   Use `--bits=64` with the 64-bit images. The software is installed to `installed<toolchain><bits>`, e.g.
   `installedGNU32`; another location can be chosen with `--prefix=/full/path`.
5. The container can be left with `exit`; to come back use `docker start jade_soft` followed by `docker attach jade_soft`.

## <a name="test">"Testing the installed software"</a>

While still attached to the container, run the test suite with exactly the same options that were used for `jadeinstall.sh`:

```
sh jadetest.sh --bits=32
```

The tests are a CMake/CTest project (`test/` in the repository). They form a chain that shows the complete
workflow on a small data sample shipped with the software and on simulated events:

* real data: `fptobos` (conversion of the archived FPACK tape to the BOS format) → `superv` (reconstruction) →
  `ze4v` → `jzread` → `jtjob` (HBOOK ntuple) → `jade_h2root` (ROOT ntuple) → ROOT analyses (thrust, energies, jets with FastJet);
* Monte Carlo: Pythia8 (HepMC3 events) → `convert_hepmc_to_jade` (CPROD format) → `mcjade` (detector simulation) →
  `superv` → the same ntuple and analysis steps;
* the Fortran analysis `k0s` (K<sup>0</sup><sub>S</sub> → π<sup>+</sup>π<sup>−</sup>), a muon pair sample with the simulation of the muon chambers,
  the historic PYTHIA 5.7 generator, and the interactive event display `jadez`.

The results (BOS files, ntuples, ROOT files and PDF pictures) are in `build<toolchain><bits>/test`, e.g. `buildGNU32/test`.
The event display tests need a virtual X server (`xvfb-run`, included in the containers) and are skipped otherwise.

## <a name="examples">"Analysing JADE data: the examples"</a>

The [JADE primary datasets](/record/26999) are the archived JADE data tapes in the `FPACK` format.
To be analysed they are converted to the `BOS` format with `fptobos` and reconstructed with `superv`.
The installation contains two self-contained example analyses (`<prefix>/share/JADE/examples`), each a small CMake
project that uses the installed software through `find_package(JADE)`:

* `k0s`: `fptobos` → `superv` → `k0s`, a Fortran analysis of K<sup>0</sup><sub>S</sub> → π<sup>+</sup>π<sup>−</sup> decays;
* `root_analysis`: `fptobos` → `superv` → `ze4v` → `jzread` → `jtjob` → `jade_h2root` → `ROOT_analysis_1`, thrust and energies with ROOT.

To run an example on a downloaded data tape:

```
cmake -S installedGNU32/share/JADE/examples/k0s -B build_k0s \
      -DCMAKE_PREFIX_PATH=$(pwd)/installedGNU32 \
      -DJADE_EXAMPLE_DATA=<directory with the tapes> -DJADE_EXAMPLE_TAPE=<tape in it, e.g. JAD073/file006>
cmake --build build_k0s
ctest --test-dir build_k0s
```

Without `JADE_EXAMPLE_DATA` the small sample tape of the test suite is used. The results are in `build_k0s/run`.
The programs read their steering cards from the standard input; the cards of the examples and of the
test suite (`test/cards`) are a good starting point for own analyses.

## <a name="native">"Building the JADE software natively"</a>

The software can also be built without a container. The dependencies are a C++11 and a Fortran compiler,
`cmake` (3.10 or higher), ROOT 6, HepMC3, CERNLIB (2022 or newer), LAPACK/BLAS, X11 and Motif, and, for the tests, Pythia8.
The tested platforms are CentOS Stream 9 and 10 and Fedora 45 with the GNU compilers (x86_64, i686 on x86_64, aarch64);
the Intel oneAPI and NVIDIA HPC SDK compilers were tested by hand. For CentOS Stream the CERNLIB packages are available from the
COPR repository `averbyts/JADE`; for macOS Homebrew recipes are provided in the repository. The detailed instructions are in the
[README of the repository](https://github.com/andriish/JADE/blob/master/README.md).

See also [Understanding JADE software](/docs/jade-software) and
[Understanding JADE MC generation](/docs/jade-mc-generation).
