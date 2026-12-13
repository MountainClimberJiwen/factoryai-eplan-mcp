# Build, execute, and verify

## Before build

1. Run `probe_eplan.ps1 -AsJson`.
2. Select one installation and confirm its Platform `Bin` contains AF, Base, DataModel, and HEServices API assemblies.
3. Confirm the generated manifest targets the intended EPLAN major version.
4. Confirm the `.elk` is a writable copy and is not open elsewhere.

## Build

Run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_eplan_job.ps1 build <manifest.json>
```

Pass `-EplanBin <path>` before `build` when auto-discovery selects the wrong installation. The build uses the installed .NET Framework C# compiler and the selected EPLAN assemblies. A successful compilation is not proof that the active EPLAN license will load the add-in.

## Execute

Execution changes the project. Obtain explicit user approval for the exact target path. Then run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_eplan_job.ps1 execute <manifest.json>
```

The runner deletes only the previous status file, registers the generated DLL, calls the generated action through `ProjectAction` with `OpenMode:Exclusive`, verifies the status token, and optionally unregisters the per-job add-in.

Run only a manifest generated in the current trusted workspace. Before registration,
the runner requires the source, DLL, build report, and status path to be direct
children of the job folder and checks the recorded source and DLL hashes. These
checks detect accidental or casual artifact replacement; they are not a digital
signature for accepting jobs from an untrusted party.

Pass `-KeepRegistered` when diagnosing module loading. Pass `-EplanExecutable` or `-EplanBin` when discovery is ambiguous. Never add `/Quiet` while diagnosing a dialog-dependent or license failure if it hides needed information.

## Verify

Run verification independently when needed:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_eplan_job.ps1 verify <manifest.json>
```

Accept the run only when the status token, action name, target project, and all expected counts match. Then open the project in the matching EPLAN version, inspect every affected page, run the organization's project check/ERC scheme, and review EPLAN's message system.

If no status file appears, treat the run as unknown or failed even when the EPLAN process exits with code 0. Check module registration, API license/signing, project open mode, symbol master data, EPLAN messages, and the exact executable/version.
