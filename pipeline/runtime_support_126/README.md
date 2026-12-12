# Original Bambu runtime metadata and profiles

These four files are the exact originals used by run 109 and required by
pipeline129's `../runtime.lock.json`. They were omitted from the original
source handoff along with the external runtime bundle. This separate supplement
supplies them without modifying the pipeline or its pinned hashes.

- `bambu-release.json`
- `profiles/machine.json`
- `profiles/filament.json`
- `profiles/process.json`

All four SHA-256 hashes match the existing runtime lock. These are the original
exported profiles, not replacements from a newer Bambu release. Preserve their
bytes; reformatting JSON changes its hash. `MANIFEST.json` records sizes/hashes.

## Install on the new host

1. Keep the already provisioned Bambu Studio and Xvfb runtime. These four JSON
   files are a supplement, not the full executable/dependency bundle.
2. Find the `bambu` directory in the runtime JSON used by your console/experiment.
   Copy this folder's `bambu-release.json` into that directory and the three
   profile files into its `profiles/` subdirectory. Back up differing existing
   files first.
3. Verify both the source and installed copies against `MANIFEST.json` and
   `../runtime.lock.json`. Do not change the expected lock hashes.
4. Run the existing doctor with your runtime configuration:

   ```bash
   python -m mechascent.cli doctor --runtime /absolute/path/to/runtime.local.json
   ```

   Require `READY`, then follow `../SETUP_AND_RUN129.md` for sandbox validation.
   A successful check of these files alone does not verify every runtime binary
   or authorize a paid experiment.

The release metadata includes the original AppImage URL/hash for provenance.
It does not assert that an arbitrary locally installed executable matches the
pinned binary. This supplement contains no credentials or provider configuration
and does not address the separate Qwen workspace-URL requirement.
