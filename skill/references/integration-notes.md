# EPLAN integration notes

## Contents

- Recommended architecture
- Version and framework compatibility
- Licensing and signing
- Script and action limits
- Deployment guidance

## Recommended architecture

Use this boundary:

`Codex skill -> validated JSON -> generated EPLAN add-in -> EPLAN action -> status JSON`

The skill must not load EPLAN assemblies into Codex or Python. Compile the bridge against the exact assemblies installed with the selected EPLAN version. EPLAN owns project locking, undo, the data model, connection generation, and messages.

## Version and framework compatibility

| EPLAN Platform | Framework baseline |
| --- | --- |
| 2.8 and older | .NET Framework 4.5.2 |
| 2.9 through 2023 | .NET Framework 4.7.2 |
| 2024 through 2026 | .NET Framework 4.8.1 |

Probe the machine and compile per installed major version. Do not copy API DLLs between versions, publish them as generic dependencies, or assume an untested future version is compatible. EPLAN 2026 API documentation currently identifies API version 2026.0.3 and recommends Visual Studio 2022 for development.

The build helper accepts current assembly names such as `Eplan.EplApi.DataModel.dll` and legacy names such as `Eplan.EplApi.DataModelu.dll`.

## Licensing and signing

Object-level generation uses EPLAN DataModel and HEServices and therefore belongs to the EPLAN API integration surface. Installing EPLAN API DLLs does not prove that the active license permits a custom add-in.

- Development licenses may load unsigned development assemblies and can have project-size limitations.
- Production/customer execution normally needs the appropriate EPLAN API entitlement, an API Runtime application option, and an EPLAN/EADN-signed assembly.
- Every assembly that directly or indirectly calls EPLAN API may be subject to signing requirements.
- Do not embed EPLAN credentials, signing PATs, or license files in a skill, specification, manifest, or generated source.

Confirm the commercial combination with EPLAN for the exact product edition, major version, user count, internal versus customer distribution, and unattended execution scenario.

## Script and action limits

EPLAN can run C# and VB.NET scripts and exposes many command-line actions. The 2026 script page contains conflicting license wording, and ordinary script references do not expose the complete DataModel/HEServices drawing surface. Consequently, this skill does not use scripts as a claimed license-free route to arbitrary object creation.

Built-in actions remain useful for project open/close, backup/restore, import/export, reports, checks, and other documented functions. They are not a general replacement for DataModel writes.

## Deployment guidance

For development, compile a per-job add-in and register it with `EplApiModuleAction`. For a maintained team or customer tool, replace per-job source generation with a stable signed `net472`/`net481` bridge or EPLAN add-on that accepts validated JSON/IPC. Package binaries under the add-on `BIN` folder, configuration under `CFG`, and smoke-test every supported EPLAN major version.

Use eBuild or EPLAN Engineering Configuration when template-driven project generation is available and better matches the organization's licenses and master-data strategy.
