# EPLAN automation job specification

## Contents

- Top-level fields
- Page fields
- Function operation
- Connection-line operation
- Validation rules
- Runtime behavior

## Top-level fields

```json
{
  "schema_version": "1.0",
  "job": {
    "name": "motor-starter",
    "target_project": "C:\\\\Projects\\\\EPLAN\\Motor-Starter-Copy.elk",
    "eplan_version": "auto",
    "variant": "Electric P8"
  },
  "drawing": { "grid_mm": 1.0 },
  "safety": {
    "project_copy_confirmed": true,
    "require_exclusive": true
  },
  "pages": [],
  "operations": []
}
```

- `schema_version` must be `1.0`.
- `job.name` is a short human-readable name and is normalized for generated identifiers.
- `job.target_project` must be an absolute `.elk` path. The generator never creates or upgrades this project.
- `job.eplan_version` is `auto` or a major version such as `2022` or `2026`.
- `job.variant` defaults to `Electric P8`.
- `drawing.grid_mm` is a positive number. All coordinates must align to it.
- `safety.project_copy_confirmed` must be `true` before generation.
- `safety.require_exclusive` must remain `true` in schema 1.0.

Unknown fields are rejected so misspellings do not silently alter a drawing.

## Page fields

```json
{
  "id": "power",
  "type": "Circuit",
  "plant": "P1",
  "location": "L1",
  "counter": 1
}
```

- `id` is a job-local identifier used by operations.
- `type` currently supports only `Circuit` (multi-line schematic).
- `plant`, `location`, and `counter` become identifying EPLAN page properties.
- Page identifiers and `(plant, location, counter)` tuples must be unique.
- A name conflict in the target project aborts and rolls back the whole job.

## Function operation

```json
{
  "id": "q1",
  "type": "function",
  "page": "power",
  "symbol_library": "IEC_symbol",
  "symbol": "QL3_1",
  "variant": 0,
  "name": "=P1+L1-Q1",
  "visible_name": "Q1",
  "position": { "x": 80.0, "y": 120.0 },
  "is_main_function": true,
  "connection_designations": ["1", "2", "3"]
}
```

- `symbol_library`, `symbol`, and zero-based `variant` must match master data available to the target project. Do not infer these values.
- `name` is the full identifying device tag; it must be unique in the job.
- `visible_name` is optional and defaults to `name`.
- `position` is in millimeters.
- `connection_designations` maps array item 0 to EPLAN property index 1.

Do not invent optional values. When the requirement or verified project master
data does not provide them, omit `visible_name`, `is_main_function`, and
`connection_designations`; normalization uses `name`, `false`, and an empty
array respectively. Connection designations are electrical properties, not a
way to identify graphical wire endpoints.

## Connection-line operation

```json
{
  "id": "w1",
  "type": "connection_line",
  "page": "power",
  "points": [
    { "x": 84.0, "y": 120.0 },
    { "x": 100.0, "y": 120.0 },
    { "x": 100.0, "y": 100.0 }
  ]
}
```

Each adjacent point pair becomes one EPLAN `DynamicConnectionLine`. Points must be distinct, grid-aligned, and horizontal or vertical. Endpoints should coincide with known graphical connection points. The generator does not guess pin locations or route around symbols.

## Validation rules

- IDs use letters, digits, `_`, `-`, and `.` and are unique within their scope.
- Text values may not contain control characters.
- Coordinates are finite, between `-100000` and `100000` mm, and grid-aligned.
- Counters are positive integers; symbol variants are integers from 0 through 7.
- Every operation references a declared page.
- A connection line contains at least two points and no zero-length or diagonal segment.
- With `--check-paths`, the target project must exist as a file.
- Generation refuses an existing non-empty output folder unless `--force` is explicitly given.

## Runtime behavior

The generated add-in is invoked inside `ProjectAction`. It verifies the active project's absolute link path, preloads all requested symbol variants, creates all objects inside one `UndoStep`, calls `Generate.Connections`, and writes a status JSON file. Any exception triggers `DoUndo()` and a failure status. The manifest's execution token prevents a stale status file from being accepted.
