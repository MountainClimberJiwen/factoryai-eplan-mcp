#!/usr/bin/env python3
"""Validate EPLAN drawing specifications and generate tokenized API add-ins."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import ntpath
import re
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, MutableMapping, Sequence, Tuple


SCHEMA_VERSION = "1.0"
MANIFEST_VERSION = "1.0"
ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
MAX_COORDINATE = 100000.0

TOP_LEVEL_FIELDS = {"schema_version", "job", "drawing", "safety", "pages", "operations"}
JOB_FIELDS = {"name", "target_project", "eplan_version", "variant"}
DRAWING_FIELDS = {"grid_mm"}
SAFETY_FIELDS = {"project_copy_confirmed", "require_exclusive"}
PAGE_FIELDS = {"id", "type", "plant", "location", "counter"}
FUNCTION_FIELDS = {
    "id",
    "type",
    "page",
    "symbol_library",
    "symbol",
    "variant",
    "name",
    "visible_name",
    "position",
    "is_main_function",
    "connection_designations",
}
CONNECTION_LINE_FIELDS = {"id", "type", "page", "points"}
POINT_FIELDS = {"x", "y"}


class SpecValidator:
    def __init__(self, spec: Any, spec_path: Path, check_paths: bool = False) -> None:
        self.spec = spec
        self.spec_path = spec_path
        self.check_paths = check_paths
        self.errors: List[str] = []

    def error(self, path: str, message: str) -> None:
        self.errors.append(f"{path}: {message}")

    def expect_object(self, value: Any, path: str) -> Mapping[str, Any] | None:
        if not isinstance(value, dict):
            self.error(path, "must be an object")
            return None
        return value

    def expect_array(self, value: Any, path: str) -> List[Any] | None:
        if not isinstance(value, list):
            self.error(path, "must be an array")
            return None
        return value

    def reject_unknown(self, obj: Mapping[str, Any], allowed: set[str], path: str) -> None:
        for key in sorted(set(obj) - allowed):
            self.error(f"{path}.{key}", "unknown field")

    def require_fields(self, obj: Mapping[str, Any], required: Iterable[str], path: str) -> None:
        for key in sorted(required):
            if key not in obj:
                self.error(f"{path}.{key}", "is required")

    def validate_text(
        self,
        value: Any,
        path: str,
        *,
        minimum: int = 1,
        maximum: int = 256,
    ) -> str | None:
        if not isinstance(value, str):
            self.error(path, "must be a string")
            return None
        if not minimum <= len(value) <= maximum:
            self.error(path, f"length must be between {minimum} and {maximum}")
        if any(ord(character) < 32 or ord(character) == 127 for character in value):
            self.error(path, "must not contain control characters")
        return value

    def validate_id(self, value: Any, path: str) -> str | None:
        text = self.validate_text(value, path, maximum=64)
        if text is not None and not ID_RE.fullmatch(text):
            self.error(path, "must start with a letter and contain only letters, digits, _, -, or .")
        return text

    def validate_bool(self, value: Any, path: str) -> bool | None:
        if not isinstance(value, bool):
            self.error(path, "must be a boolean")
            return None
        return value

    def validate_integer(
        self,
        value: Any,
        path: str,
        *,
        minimum: int,
        maximum: int,
    ) -> int | None:
        if isinstance(value, bool) or not isinstance(value, int):
            self.error(path, "must be an integer")
            return None
        if not minimum <= value <= maximum:
            self.error(path, f"must be between {minimum} and {maximum}")
        return value

    def validate_number(
        self,
        value: Any,
        path: str,
        *,
        minimum: float,
        maximum: float,
    ) -> float | None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            self.error(path, "must be a number")
            return None
        number = float(value)
        if not math.isfinite(number):
            self.error(path, "must be finite")
            return None
        if not minimum <= number <= maximum:
            self.error(path, f"must be between {minimum:g} and {maximum:g}")
        return number

    def validate_point(self, value: Any, path: str, grid: float) -> Tuple[float, float] | None:
        point = self.expect_object(value, path)
        if point is None:
            return None
        self.reject_unknown(point, POINT_FIELDS, path)
        self.require_fields(point, POINT_FIELDS, path)
        x = self.validate_number(point.get("x"), f"{path}.x", minimum=-MAX_COORDINATE, maximum=MAX_COORDINATE)
        y = self.validate_number(point.get("y"), f"{path}.y", minimum=-MAX_COORDINATE, maximum=MAX_COORDINATE)
        for coordinate, coordinate_path in ((x, f"{path}.x"), (y, f"{path}.y")):
            if coordinate is not None:
                ratio = coordinate / grid
                if abs(ratio - round(ratio)) > 1e-7:
                    self.error(coordinate_path, f"must align to drawing.grid_mm ({grid:g} mm)")
        if x is None or y is None:
            return None
        return x, y

    def validate(self) -> List[str]:
        root = self.expect_object(self.spec, "$")
        if root is None:
            return self.errors
        self.reject_unknown(root, TOP_LEVEL_FIELDS, "$")
        self.require_fields(root, {"schema_version", "job", "safety", "pages", "operations"}, "$")

        if root.get("schema_version") != SCHEMA_VERSION:
            self.error("$.schema_version", f"must equal {SCHEMA_VERSION!r}")

        job = self.expect_object(root.get("job"), "$.job")
        if job is not None:
            self.reject_unknown(job, JOB_FIELDS, "$.job")
            self.require_fields(job, {"name", "target_project"}, "$.job")
            self.validate_text(job.get("name"), "$.job.name", maximum=80)
            project_text = self.validate_text(job.get("target_project"), "$.job.target_project", maximum=1024)
            if project_text is not None:
                if not ntpath.isabs(project_text):
                    self.error("$.job.target_project", "must be an absolute Windows path")
                if not project_text.lower().endswith(".elk"):
                    self.error("$.job.target_project", "must reference a writable .elk project link file")
                if self.check_paths and not Path(project_text).is_file():
                    self.error("$.job.target_project", "file does not exist")
            version = job.get("eplan_version", "auto")
            if not isinstance(version, (str, int)) or isinstance(version, bool):
                self.error("$.job.eplan_version", "must be 'auto' or an EPLAN major version")
            elif str(version) != "auto" and not re.fullmatch(r"(?:20\d{2}|[2-9])", str(version)):
                self.error("$.job.eplan_version", "must be 'auto' or a major version such as 2022 or 2026")
            self.validate_text(job.get("variant", "Electric P8"), "$.job.variant", maximum=80)

        drawing = root.get("drawing", {"grid_mm": 1.0})
        drawing_obj = self.expect_object(drawing, "$.drawing")
        grid = 1.0
        if drawing_obj is not None:
            self.reject_unknown(drawing_obj, DRAWING_FIELDS, "$.drawing")
            grid_value = self.validate_number(
                drawing_obj.get("grid_mm", 1.0),
                "$.drawing.grid_mm",
                minimum=0.01,
                maximum=100.0,
            )
            if grid_value is not None:
                grid = grid_value

        safety = self.expect_object(root.get("safety"), "$.safety")
        if safety is not None:
            self.reject_unknown(safety, SAFETY_FIELDS, "$.safety")
            self.require_fields(safety, {"project_copy_confirmed", "require_exclusive"}, "$.safety")
            copy_confirmed = self.validate_bool(safety.get("project_copy_confirmed"), "$.safety.project_copy_confirmed")
            exclusive = self.validate_bool(safety.get("require_exclusive"), "$.safety.require_exclusive")
            if copy_confirmed is False:
                self.error("$.safety.project_copy_confirmed", "must be true before generation")
            if exclusive is False:
                self.error("$.safety.require_exclusive", "must be true in schema 1.0")

        page_ids: set[str] = set()
        page_names: set[Tuple[str, str, int]] = set()
        pages = self.expect_array(root.get("pages"), "$.pages")
        if pages is not None:
            if not 1 <= len(pages) <= 100:
                self.error("$.pages", "must contain between 1 and 100 pages")
            for index, value in enumerate(pages):
                path = f"$.pages[{index}]"
                page = self.expect_object(value, path)
                if page is None:
                    continue
                self.reject_unknown(page, PAGE_FIELDS, path)
                self.require_fields(page, PAGE_FIELDS, path)
                page_id = self.validate_id(page.get("id"), f"{path}.id")
                if page_id is not None:
                    if page_id in page_ids:
                        self.error(f"{path}.id", "duplicate page id")
                    page_ids.add(page_id)
                if page.get("type") != "Circuit":
                    self.error(f"{path}.type", "only 'Circuit' is supported")
                plant = self.validate_text(page.get("plant"), f"{path}.plant", maximum=64)
                location = self.validate_text(page.get("location"), f"{path}.location", maximum=64)
                counter = self.validate_integer(page.get("counter"), f"{path}.counter", minimum=1, maximum=999999)
                if plant is not None and location is not None and counter is not None:
                    page_name = (plant, location, counter)
                    if page_name in page_names:
                        self.error(path, "duplicate (plant, location, counter) page identity")
                    page_names.add(page_name)

        operations = self.expect_array(root.get("operations"), "$.operations")
        operation_ids: set[str] = set()
        function_names: set[str] = set()
        if operations is not None:
            if not 1 <= len(operations) <= 5000:
                self.error("$.operations", "must contain between 1 and 5000 operations")
            total_segments = 0
            for index, value in enumerate(operations):
                path = f"$.operations[{index}]"
                operation = self.expect_object(value, path)
                if operation is None:
                    continue
                operation_type = operation.get("type")
                allowed = FUNCTION_FIELDS if operation_type == "function" else CONNECTION_LINE_FIELDS
                if operation_type not in {"function", "connection_line"}:
                    self.error(f"{path}.type", "must be 'function' or 'connection_line'")
                    allowed = set(operation)
                self.reject_unknown(operation, allowed, path)
                base_required = {"id", "type", "page"}
                required = base_required | (
                    {"symbol_library", "symbol", "variant", "name", "position"}
                    if operation_type == "function"
                    else {"points"}
                )
                self.require_fields(operation, required, path)
                operation_id = self.validate_id(operation.get("id"), f"{path}.id")
                if operation_id is not None:
                    if operation_id in operation_ids:
                        self.error(f"{path}.id", "duplicate operation id")
                    operation_ids.add(operation_id)
                page_reference = self.validate_id(operation.get("page"), f"{path}.page")
                if page_reference is not None and page_reference not in page_ids:
                    self.error(f"{path}.page", "references an undeclared page")

                if operation_type == "function":
                    self.validate_text(operation.get("symbol_library"), f"{path}.symbol_library", maximum=128)
                    self.validate_text(operation.get("symbol"), f"{path}.symbol", maximum=128)
                    self.validate_integer(operation.get("variant"), f"{path}.variant", minimum=0, maximum=7)
                    name = self.validate_text(operation.get("name"), f"{path}.name", maximum=256)
                    if name is not None:
                        if name in function_names:
                            self.error(f"{path}.name", "duplicate function name in this job")
                        function_names.add(name)
                    if "visible_name" in operation:
                        self.validate_text(operation.get("visible_name"), f"{path}.visible_name", maximum=256)
                    if "is_main_function" in operation:
                        self.validate_bool(operation.get("is_main_function"), f"{path}.is_main_function")
                    self.validate_point(operation.get("position"), f"{path}.position", grid)
                    designations = operation.get("connection_designations", [])
                    designation_list = self.expect_array(designations, f"{path}.connection_designations")
                    if designation_list is not None:
                        if len(designation_list) > 64:
                            self.error(f"{path}.connection_designations", "must contain at most 64 values")
                        for designation_index, designation in enumerate(designation_list):
                            self.validate_text(
                                designation,
                                f"{path}.connection_designations[{designation_index}]",
                                maximum=32,
                            )

                elif operation_type == "connection_line":
                    points = self.expect_array(operation.get("points"), f"{path}.points")
                    if points is not None:
                        if not 2 <= len(points) <= 34:
                            self.error(f"{path}.points", "must contain between 2 and 34 points")
                        normalized_points: List[Tuple[float, float] | None] = []
                        for point_index, point in enumerate(points):
                            normalized_points.append(self.validate_point(point, f"{path}.points[{point_index}]", grid))
                        total_segments += max(0, len(points) - 1)
                        for point_index in range(len(normalized_points) - 1):
                            first = normalized_points[point_index]
                            second = normalized_points[point_index + 1]
                            if first is None or second is None:
                                continue
                            if first == second:
                                self.error(f"{path}.points[{point_index + 1}]", "creates a zero-length segment")
                            elif first[0] != second[0] and first[1] != second[1]:
                                self.error(f"{path}.points[{point_index + 1}]", "creates a diagonal segment; only orthogonal routing is supported")
            if total_segments > 10000:
                self.error("$.operations", "contains more than 10000 connection-line segments")

        return self.errors


def load_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            return json.load(handle)
    except FileNotFoundError as exc:
        raise ValueError(f"File not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path}: line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc


def normalize_spec(spec: Mapping[str, Any]) -> Dict[str, Any]:
    normalized: Dict[str, Any] = copy.deepcopy(dict(spec))
    normalized.setdefault("drawing", {})
    normalized["drawing"].setdefault("grid_mm", 1.0)
    normalized["job"].setdefault("eplan_version", "auto")
    normalized["job"]["eplan_version"] = str(normalized["job"]["eplan_version"])
    normalized["job"].setdefault("variant", "Electric P8")
    for page in normalized["pages"]:
        page.setdefault("type", "Circuit")
    for operation in normalized["operations"]:
        if operation["type"] == "function":
            operation.setdefault("visible_name", operation["name"])
            operation.setdefault("is_main_function", False)
            operation.setdefault("connection_designations", [])
    normalized["job"]["target_project"] = ntpath.abspath(normalized["job"]["target_project"])
    return normalized


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def normalized_slug(value: str, maximum: int = 32) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-").lower()
    if not slug:
        slug = "job"
    if not slug[0].isalpha():
        slug = "job-" + slug
    return slug[:maximum].rstrip("-")


def pascal_identifier(value: str, maximum: int = 32) -> str:
    pieces = re.findall(r"[A-Za-z0-9]+", value)
    result = "".join(piece[:1].upper() + piece[1:] for piece in pieces) or "Job"
    if not result[0].isalpha():
        result = "Job" + result
    return result[:maximum]


def csharp_string(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", "\\r")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def csharp_number(value: int | float) -> str:
    number = float(value)
    text = format(number, ".15g")
    if "e" not in text.lower() and "." not in text:
        text += ".0"
    return text


def emit_symbol_preflight(operations: Sequence[Mapping[str, Any]]) -> Tuple[List[str], Dict[Tuple[str, str, int], str]]:
    lines: List[str] = []
    symbols: Dict[Tuple[str, str, int], str] = {}
    for operation in operations:
        if operation["type"] != "function":
            continue
        key = (operation["symbol_library"], operation["symbol"], int(operation["variant"]))
        if key in symbols:
            continue
        index = len(symbols)
        variable = f"symbolVariant{index}"
        symbols[key] = variable
        lines.extend(
            [
                f"            SymbolLibrary symbolLibrary{index} = new SymbolLibrary(project, {csharp_string(key[0])});",
                f"            Symbol symbol{index} = new Symbol(symbolLibrary{index}, {csharp_string(key[1])});",
                f"            SymbolVariant {variable} = new SymbolVariant();",
                f"            {variable}.Initialize(symbol{index}, {key[2]});",
            ]
        )
    return lines, symbols


def generate_csharp(spec: Mapping[str, Any], manifest: Mapping[str, Any]) -> str:
    pages: Sequence[Mapping[str, Any]] = spec["pages"]
    operations: Sequence[Mapping[str, Any]] = spec["operations"]
    page_variables = {page["id"]: f"page{index}" for index, page in enumerate(pages)}
    preflight_lines, symbol_variables = emit_symbol_preflight(operations)

    mutation_lines: List[str] = []
    for index, page in enumerate(pages):
        variable = page_variables[page["id"]]
        mutation_lines.extend(
            [
                f"                PagePropertyList pageProperties{index} = new PagePropertyList();",
                f"                pageProperties{index}[Properties.Page.DESIGNATION_PLANT] = {csharp_string(page['plant'])};",
                f"                pageProperties{index}[Properties.Page.DESIGNATION_LOCATION] = {csharp_string(page['location'])};",
                f"                pageProperties{index}[Properties.Page.PAGE_COUNTER] = {int(page['counter'])};",
                f"                Page {variable} = new Page();",
                f"                {variable}.Create(project, DocumentTypeManager.DocumentType.Circuit, pageProperties{index});",
                "                createdPages++;",
            ]
        )

    function_index = 0
    segment_index = 0
    for operation in operations:
        page_variable = page_variables[operation["page"]]
        if operation["type"] == "function":
            key = (operation["symbol_library"], operation["symbol"], int(operation["variant"]))
            symbol_variable = symbol_variables[key]
            variable = f"function{function_index}"
            position = operation["position"]
            mutation_lines.extend(
                [
                    f"                Eplan.EplApi.DataModel.Function {variable} = new Eplan.EplApi.DataModel.Function();",
                    f"                {variable}.Create({page_variable}, {symbol_variable});",
                    f"                {variable}.Name = {csharp_string(operation['name'])};",
                    f"                {variable}.VisibleName = {csharp_string(operation['visible_name'])};",
                    f"                {variable}.Location = new PointD({csharp_number(position['x'])}, {csharp_number(position['y'])});",
                    f"                {variable}.ManualPlacementType = {page_variable}.PageType;",
                    f"                {variable}.IsMainFunction = {str(bool(operation['is_main_function'])).lower()};",
                ]
            )
            for designation_index, designation in enumerate(operation["connection_designations"], start=1):
                mutation_lines.append(
                    f"                {variable}.Properties.FUNC_CONNECTIONDESIGNATION[{designation_index}] = {csharp_string(designation)};"
                )
            mutation_lines.append("                createdFunctions++;")
            function_index += 1
        else:
            points = operation["points"]
            for point_index in range(len(points) - 1):
                first = points[point_index]
                second = points[point_index + 1]
                variable = f"connectionLine{segment_index}"
                mutation_lines.extend(
                    [
                        f"                DynamicConnectionLine {variable} = new DynamicConnectionLine();",
                        f"                {variable}.Create({page_variable});",
                        f"                {variable}.SetGraphics(new PointD({csharp_number(first['x'])}, {csharp_number(first['y'])}), new PointD({csharp_number(second['x'])}, {csharp_number(second['y'])}));",
                        "                createdSegments++;",
                    ]
                )
                segment_index += 1

    preflight_block = "\n".join(preflight_lines)
    mutation_block = "\n".join(mutation_lines)
    source = rf'''using System;
using System.IO;
using System.Reflection;
using System.Text;
using Eplan.EplApi.ApplicationFramework;
using Eplan.EplApi.Base;
using Eplan.EplApi.DataModel;
using Eplan.EplApi.DataModel.MasterData;
using Eplan.EplApi.HEServices;

[assembly: AssemblyTitle({csharp_string(manifest['assembly']['title'])})]
[assembly: AssemblyProduct("Codex EPLAN Automation Job")]
[assembly: AssemblyVersion("1.0.0.0")]

public sealed class {manifest['assembly']['module_class']} : IEplAddIn
{{
    public bool OnRegister(ref bool loadOnStart)
    {{
        loadOnStart = true;
        return true;
    }}

    public bool OnUnregister() {{ return true; }}
    public bool OnInit() {{ return true; }}
    public bool OnInitGui() {{ return true; }}
    public bool OnExit() {{ return true; }}
}}

public sealed class {manifest['action']['class']} : IEplAction
{{
    private const string ActionName = {csharp_string(manifest['action']['name'])};
    private const string ExecutionToken = {csharp_string(manifest['verification']['execution_token_must_equal'])};
    private const string ExpectedProject = {csharp_string(manifest['target']['project'])};
    private const string ExpectedStatus = {csharp_string(manifest['files']['status'])};

    public bool Execute(ActionCallingContext context)
    {{
        string statusPath = ExpectedStatus;
        string suppliedStatus = null;
        context.GetParameter("StatusFile", ref suppliedStatus);
        if (!String.IsNullOrEmpty(suppliedStatus))
        {{
            suppliedStatus = Path.GetFullPath(suppliedStatus);
            if (!PathsEqual(suppliedStatus, ExpectedStatus))
            {{
                return false;
            }}
            statusPath = suppliedStatus;
        }}

        int createdPages = 0;
        int createdFunctions = 0;
        int createdSegments = 0;
        try
        {{
            SelectionSet selection = new SelectionSet();
            selection.LockProjectByDefault = true;
            Project project = selection.GetCurrentProject(false);
            if (project == null)
            {{
                throw new InvalidOperationException("ProjectAction did not provide a current project.");
            }}
            if (!PathsEqual(project.ProjectLinkFilePath, ExpectedProject))
            {{
                throw new InvalidOperationException("Current project does not match the manifest target.");
            }}

{preflight_block}

            UndoStep undo = null;
            try
            {{
                undo = new UndoManager().CreateUndoStep();
{mutation_block}
                new Generate().Connections(project);
            }}
            catch
            {{
                if (undo != null)
                {{
                    undo.DoUndo();
                }}
                throw;
            }}
            finally
            {{
                if (undo != null)
                {{
                    undo.Dispose();
                }}
            }}

            WriteStatus(statusPath, "success", "", project.ProjectLinkFilePath, createdPages, createdFunctions, createdSegments);
            return true;
        }}
        catch (Exception exception)
        {{
            try
            {{
                WriteStatus(statusPath, "failure", exception.GetType().FullName + ": " + exception.Message, ExpectedProject, createdPages, createdFunctions, createdSegments);
            }}
            catch
            {{
            }}
            return false;
        }}
    }}

    public bool OnRegister(ref string name, ref int ordinal)
    {{
        name = ActionName;
        ordinal = 20;
        return true;
    }}

    public void GetActionProperties(ref ActionProperties actionProperties)
    {{
    }}

    private static bool PathsEqual(string first, string second)
    {{
        if (String.IsNullOrEmpty(first) || String.IsNullOrEmpty(second))
        {{
            return false;
        }}
        return String.Equals(Path.GetFullPath(first), Path.GetFullPath(second), StringComparison.OrdinalIgnoreCase);
    }}

    private static string JsonEscape(string value)
    {{
        if (value == null)
        {{
            return "";
        }}
        StringBuilder builder = new StringBuilder();
        foreach (char character in value)
        {{
            switch (character)
            {{
                case '\\': builder.Append("\\\\"); break;
                case '"': builder.Append("\\\""); break;
                case '\n': builder.Append("\\n"); break;
                case '\r': builder.Append("\\r"); break;
                case '\t': builder.Append("\\t"); break;
                default:
                    if (character < 32)
                    {{
                        builder.Append("\\u");
                        builder.Append(((int)character).ToString("x4"));
                    }}
                    else
                    {{
                        builder.Append(character);
                    }}
                    break;
            }}
        }}
        return builder.ToString();
    }}

    private static void WriteStatus(
        string path,
        string status,
        string message,
        string project,
        int pages,
        int functions,
        int segments)
    {{
        string directory = Path.GetDirectoryName(path);
        if (!String.IsNullOrEmpty(directory))
        {{
            Directory.CreateDirectory(directory);
        }}
        string json = "{{"
            + "\"status\":\"" + JsonEscape(status) + "\","
            + "\"execution_token\":\"" + JsonEscape(ExecutionToken) + "\","
            + "\"action_name\":\"" + JsonEscape(ActionName) + "\","
            + "\"project\":\"" + JsonEscape(project) + "\","
            + "\"message\":\"" + JsonEscape(message) + "\","
            + "\"created\":{{"
            + "\"pages\":" + pages.ToString(System.Globalization.CultureInfo.InvariantCulture) + ","
            + "\"functions\":" + functions.ToString(System.Globalization.CultureInfo.InvariantCulture) + ","
            + "\"connection_segments\":" + segments.ToString(System.Globalization.CultureInfo.InvariantCulture)
            + "}}}}";
        File.WriteAllText(path, json, new UTF8Encoding(false));
    }}
}}
'''
    return source


def prepare_output_directory(output: Path, force: bool) -> None:
    if output.exists() and not output.is_dir():
        raise ValueError(f"Output path exists and is not a directory: {output}")
    if output.exists() and any(output.iterdir()) and not force:
        raise ValueError(f"Output directory is not empty: {output}. Pass --force to overwrite generated files.")
    output.mkdir(parents=True, exist_ok=True)


def generate_job(spec: Mapping[str, Any], spec_path: Path, output: Path, force: bool) -> Dict[str, Any]:
    normalized = normalize_spec(spec)
    prepare_output_directory(output, force)
    output = output.resolve()

    slug = normalized_slug(normalized["job"]["name"])
    identifier = pascal_identifier(normalized["job"]["name"])
    execution_token = secrets.token_hex(16)
    token_short = execution_token[:8]
    action_name = f"CodexEplanDraw_{identifier[:24]}_{token_short}"
    assembly_title = f"Codex.EplAddIn.{identifier[:24]}.{token_short}"
    source_name = f"{assembly_title}.cs"
    dll_name = f"{assembly_title}.dll"
    manifest_name = f"EplanAuto_{slug}.manifest.json"
    normalized_name = f"EplanAuto_{slug}.normalized.json"
    status_name = f"EplanAuto_{slug}.status.json"
    build_report_name = f"EplanAuto_{slug}.build.json"

    functions = sum(1 for operation in normalized["operations"] if operation["type"] == "function")
    segments = sum(
        len(operation["points"]) - 1
        for operation in normalized["operations"]
        if operation["type"] == "connection_line"
    )
    canonical = canonical_json(normalized)
    manifest: Dict[str, Any] = {
        "manifest_version": MANIFEST_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "job": {
            "name": normalized["job"]["name"],
            "source_spec": str(spec_path.resolve()),
            "spec_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        },
        "target": {
            "project": ntpath.abspath(normalized["job"]["target_project"]),
            "eplan_version": normalized["job"]["eplan_version"],
            "variant": normalized["job"]["variant"],
            "open_mode": "Exclusive",
        },
        "safety": {
            "project_copy_confirmed": normalized["safety"]["project_copy_confirmed"],
            "require_exclusive": normalized["safety"]["require_exclusive"],
        },
        "action": {
            "name": action_name,
            "class": f"CodexEplanAction_{token_short}",
        },
        "assembly": {
            "title": assembly_title,
            "module_class": f"CodexEplanAddIn_{token_short}",
            "file_name": dll_name,
        },
        "expected": {
            "pages": len(normalized["pages"]),
            "functions": functions,
            "connection_segments": segments,
        },
        "verification": {
            "execution_token_must_equal": execution_token,
        },
        "files": {
            "manifest": str(output / manifest_name),
            "normalized_spec": str(output / normalized_name),
            "source": str(output / source_name),
            "dll": str(output / dll_name),
            "status": str(output / status_name),
            "build_report": str(output / build_report_name),
        },
    }

    source = generate_csharp(normalized, manifest)
    manifest["artifacts"] = {
        "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
    }
    Path(manifest["files"]["normalized_spec"]).write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    Path(manifest["files"]["source"]).write_bytes(source.encode("utf-8"))
    Path(manifest["files"]["manifest"]).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def compare_paths(first: str, second: str) -> bool:
    return ntpath.normcase(ntpath.abspath(first)) == ntpath.normcase(ntpath.abspath(second))


def verify_manifest(manifest_path: Path) -> Tuple[Dict[str, Any], int]:
    manifest = load_json(manifest_path)
    if not isinstance(manifest, dict):
        return {"status": "invalid", "errors": ["manifest must be an object"]}, 1
    errors: List[str] = []
    try:
        status_path = Path(manifest["files"]["status"])
        status = load_json(status_path)
    except (KeyError, TypeError, ValueError) as exc:
        return {"status": "unverified", "manifest": str(manifest_path), "errors": [str(exc)]}, 1

    if not isinstance(status, dict):
        errors.append("status file must contain an object")
        status = {}
    if status.get("status") != "success":
        errors.append(f"status is {status.get('status')!r}, expected 'success'")
    expected_token = manifest.get("verification", {}).get("execution_token_must_equal")
    if status.get("execution_token") != expected_token:
        errors.append("execution token does not match manifest")
    if status.get("action_name") != manifest.get("action", {}).get("name"):
        errors.append("action name does not match manifest")
    project = status.get("project")
    target_project = manifest.get("target", {}).get("project")
    if not isinstance(project, str) or not isinstance(target_project, str) or not compare_paths(project, target_project):
        errors.append("status project does not match manifest target")
    expected_counts = manifest.get("expected", {})
    actual_counts = status.get("created", {})
    for key in ("pages", "functions", "connection_segments"):
        if actual_counts.get(key) != expected_counts.get(key):
            errors.append(
                f"created.{key} is {actual_counts.get(key)!r}, expected {expected_counts.get(key)!r}"
            )
    result = {
        "status": "verified" if not errors else "unverified",
        "manifest": str(manifest_path.resolve()),
        "status_file": str(Path(manifest["files"]["status"])),
        "errors": errors,
        "created": actual_counts,
    }
    return result, 0 if not errors else 1


def validation_result(spec_path: Path, errors: Sequence[str]) -> Dict[str, Any]:
    return {
        "status": "valid" if not errors else "invalid",
        "schema_version": SCHEMA_VERSION,
        "spec": str(spec_path.resolve()),
        "errors": list(errors),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate", help="validate a JSON specification")
    validate_parser.add_argument("spec", type=Path)
    validate_parser.add_argument("--check-paths", action="store_true")

    generate_parser = subparsers.add_parser("generate", help="generate an EPLAN API add-in job")
    generate_parser.add_argument("spec", type=Path)
    generate_parser.add_argument("--output", required=True, type=Path)
    generate_parser.add_argument("--force", action="store_true")
    generate_parser.add_argument("--check-paths", action="store_true")

    verify_parser = subparsers.add_parser("verify", help="verify a manifest against its status file")
    verify_parser.add_argument("manifest", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "verify":
            result, exit_code = verify_manifest(args.manifest)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return exit_code

        spec_path: Path = args.spec
        spec = load_json(spec_path)
        errors = SpecValidator(spec, spec_path, check_paths=args.check_paths).validate()
        if args.command == "validate" or errors:
            print(json.dumps(validation_result(spec_path, errors), ensure_ascii=False, indent=2))
            return 0 if not errors else 1

        manifest = generate_job(spec, spec_path, args.output, args.force)
        print(
            json.dumps(
                {
                    "status": "generated",
                    "manifest": manifest["files"]["manifest"],
                    "source": manifest["files"]["source"],
                    "action": manifest["action"]["name"],
                    "target_project": manifest["target"]["project"],
                    "expected": manifest["expected"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    sys.exit(main())
