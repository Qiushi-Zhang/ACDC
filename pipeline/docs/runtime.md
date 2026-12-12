# Runtime provisioning

Provide the existing frozen Linux x86-64 FreeCAD/Gmsh/CalculiX bundle, Python
CAD/numerical library bundle, and Bambu Studio/Xvfb/profiles bundle. Configure their
locations using `config/runtime.local.json`. `runtime.lock.json` pins the
executables, principal CAD/numerical modules and slicing profiles. `doctor`
checks them before execution. The remaining transitive libraries must come from
the same bundles; this is not an automatic cross-platform dependency installer.

The source-owned legacy Python baseline is vendored and checked against its
original 152-file manifest. No old submissions are required. The full numerical
runtime binaries are not included, both for repository size and distribution
licensing. Do not replace them with arbitrary newer versions and call the result
the exact D6 pipeline.

Frozen source contains historical absolute paths. The new evaluator launcher
maps configured local dependency directories to those paths **inside a temporary
mount namespace**. It neither rewrites the evaluator nor changes those host
directories. Historical fixture paths in old tests are not dependencies of a new
experiment. CI runs the new offline package tests, not inaccessible old fixtures.

The designer is launched separately through `systemd-run --user --scope` with
`MemoryMax` and `MemorySwapMax=0`, then bubblewrap with a private network namespace.
Only public inputs, the current writable workspace and selected tool runtimes are
mounted. The web broker enforces the declared public-domain list. An unavailable
user bus, namespace support, or memory controller is a launch error, never an
excuse to run an unisolated agent.

Credentials enter only through the terminal prompt when explicitly running.
The evaluator information transport receives them through a private pipe, while
CAD subprocesses receive an explicit credential-free environment. No environment
key lookup, disk key cache, old service key extraction or service restart occurs.
