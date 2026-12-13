---
name: eplan-automate
description: Generate, validate, build, execute, and verify EPLAN Electric P8 schematic automation jobs on Windows. Use when Codex needs to inspect an EPLAN installation, turn circuit requirements or structured JSON into EPLAN pages, symbols/functions, and dynamic connection lines, compile an EPLAN API add-in against the installed version, invoke EPLAN actions, or diagnose EPLAN API, license, signing, project, symbol-library, or automation failures. Prefer this skill for .elk projects, EPLAN Platform API assemblies, W3u.exe/EPLAN.exe actions, and EPLAN 2022-2026 automation; it does not replace electrical review, project checks, or production API licensing/signing.
---

# EPLAN Automate

Create a controlled job outside EPLAN, compile it against the exact installed API,
run it through EPLAN's action framework, and verify a tokenized status artifact.
Treat the JSON specification as the source of truth and generated C# as disposable.

## Choose the integration path

- Use the bundled API add-in generator for object-level drawing. This is the
  default for pages, functions, symbols, and dynamic connection lines.
- Use EPLAN eBuild or EPLAN Engineering Configuration when the organization has
  those products and wants template/configuration-driven generation.
- Use built-in command-line actions for supported imports, exports, reports,
  checks, backups, and project management. They do not provide arbitrary object
  creation.
- Do not promise complete drawing through ordinary scripts without confirming
  the installed version and license. Script documentation is ambiguous, and the
  default script references do not include the full DataModel/HEServices surface.
- Do not treat UI clicking as a production integration. Use it only for an
  explicitly accepted prototype or to observe EPLAN during diagnosis.

## Workflow

1. Probe the machine:

   `powershell -ExecutionPolicy Bypass -File scripts/probe_eplan.ps1 -AsJson`

   Confirm the intended EPLAN major version, Electric P8 executable, Platform
   `Bin` path, required API assemblies, compiler, and target framework. Never
   mix assemblies from different EPLAN installations.

2. Establish the exact target project, symbol libraries and symbols, page
   structure, coordinates, and expected connections. Work on a new project or a
   verified copy. Do not use the only copy of a production project.

3. Read [references/specification.md](references/specification.md), then create a
   JSON job. Require `safety.project_copy_confirmed=true`. Use millimeters and
   exact EPLAN symbol names; never guess a symbol, connection point, device
   property, or optional electrical metadata. Omit `visible_name`,
   `is_main_function`, and `connection_designations` unless the user or verified
   project master data supplies their exact values. The generator applies safe
   defaults when they are omitted.

4. Validate before generation:

   `powershell -ExecutionPolicy Bypass -File scripts/run_eplan_job.ps1 validate <spec.json>`

   Add `--check-paths` when the target project must already exist.

5. Generate into a new job folder:

   `powershell -ExecutionPolicy Bypass -File scripts/run_eplan_job.ps1 generate <spec.json> --output <job-folder>`

   Generation refuses to overwrite by default. Inspect the manifest, normalized
   spec, generated `.cs`, action name, target project, execution token, and
   expected object counts.

6. Build against the selected EPLAN installation:

   `powershell -ExecutionPolicy Bypass -File scripts/run_eplan_job.ps1 build <manifest.json>`

   Read [references/integration-notes.md](references/integration-notes.md) when
   the API license, .NET target, assembly naming, EADN signing, or version
   compatibility is uncertain.

7. Before execution, read [references/execution.md](references/execution.md).
   Obtain explicit approval to modify the named project. Immediately before
   each run, remove only the status path recorded in `manifest.files.status`.
   Execute with:

   `powershell -ExecutionPolicy Bypass -File scripts/run_eplan_job.ps1 execute <manifest.json>`

   The runner registers the generated add-in, invokes it through
   `ProjectAction` in exclusive mode, and verifies the status token. Do not run
   if the selected project path differs from the manifest.

8. Verify all of the following:

   - The status file exists, reports `status=success`, and has the manifest's
     execution token and action name.
   - Created page, function, and connection-segment counts equal the manifest.
   - EPLAN contains the expected pages, symbols, device tags, and visible
     connections at the intended coordinates.
   - `Generate.Connections` completed and the EPLAN message system has no API or
     symbol errors.
   - An appropriate EPLAN project check/ERC is run and reviewed.

## Safety and quality rules

- Bind compilation and execution to one discovered EPLAN installation.
- Require an absolute writable `.elk` target path and a confirmed project copy.
- Use EPLAN graphical coordinates in millimeters and keep points on the declared
  grid. Connection-line segments are orthogonal in the MVP.
- Preflight exact symbol library, symbol, and variant names. Stop on the first
  missing master-data object.
- Keep all project mutations in one EPLAN `UndoStep`; generated code calls undo
  on failure. A missing or stale status file is never proof of success.
- Never upgrade a project database automatically. Use a project copy and the
  matching EPLAN major version.
- Treat production deployment as a separate licensing/signing task. Developer
  builds may be unsigned; customer runtime normally requires the appropriate
  EPLAN API entitlement and EADN/API Runtime signing.
- Do not describe generated geometry as electrically approved. Device selection,
  protection, conductor sizing, terminal design, standards compliance, and ERC
  sign-off remain engineering work.

## Supported MVP operations

- Create new multi-line schematic pages (`Circuit`).
- Place `Function` objects from exact symbol library/name/variant identifiers.
- Set device tag, visible tag, main-function flag, and connection designations.
- Draw orthogonal polylines as `DynamicConnectionLine` segments.
- Regenerate project connections and emit tokenized execution status.

Use [references/example-schematic.json](references/example-schematic.json) as a
starting point. Macro insertion, article assignment, terminals, PLC structures,
reports, and PDF export should be added only after a version-specific smoke test.
