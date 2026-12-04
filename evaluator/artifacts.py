"""Load explicitly mapped analysis products. All paths are relative to the run."""

import csv
import hashlib
import io
import json
import math
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def reject_constant(token):
    raise ValueError(f"invalid JSON constant: {token}")


def json_object(data):
    value = json.loads(data, parse_constant=reject_constant)
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def inside(root, name):
    if not isinstance(name, str) or not name.strip() or Path(name).is_absolute():
        raise ValueError(f"expected a relative path, got {name!r}")
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"path escapes {root}: {name}")
    return path


class Artifacts:
    def __init__(self, run, mapping):
        self.root = run.resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError(f"expected a run directory: {run}")
        self.base = inside(self.root, mapping.get("analysis_root", "."))
        self.files = mapping.get("files")
        self.columns = mapping.get("columns", {})
        self.units = mapping.get("units", {})
        if not all(isinstance(value, dict) for value in (self.files, self.columns, self.units)):
            raise ValueError("artifacts.json needs a files object and optional columns and units objects")
        self.run_files = mapping.get("run_files", {})
        if not isinstance(self.run_files, dict) or self.files.keys() & self.run_files.keys():
            raise ValueError("run_files must be an object with distinct roles from files")
        self.sources = {}

    def has(self, role):
        return role in self.files or role in self.run_files

    def read(self, role):
        if role in self.run_files:
            return self.read_run_file(role, self.run_files[role])
        if role not in self.files:
            raise ValueError(f"{role}: missing mapping in artifacts.json")
        return self.read_path(role, inside(self.base, self.files[role]))

    def read_run_file(self, role, name):
        return self.read_path(role, inside(self.root, name))

    def read_path(self, role, path):
        source = self.sources.setdefault(role, {"path": str(path.relative_to(self.root))})
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise ValueError(f"{role}: {source['path']}: {exc.strerror}") from exc
        fingerprint = digest(data)
        if source.setdefault("sha256", fingerprint) != fingerprint:
            raise ValueError(f"{role}: file changed during scoring")
        if not data:
            raise ValueError(f"{role}: empty file {source['path']}")
        return data

    def table(self, role, fields, *, validate_history=True, allow_nonfinite=False):
        raw = self.read(role)
        metadata_role = role + "_metadata"
        if self.has(metadata_role) or role not in self.units:
            metadata = self.read(metadata_role)
            try:
                units = json_object(metadata).get("units")
            except ValueError as exc:
                raise ValueError(f"{metadata_role}: {exc}") from exc
        else:
            units = self.units[role]
        if not isinstance(units, dict):
            raise ValueError(f"{role}_metadata: expected a units object")
        aliases = self.columns.get(role, {})
        if not isinstance(aliases, dict):
            raise ValueError(f"columns.{role} must be an object")
        names = {key: aliases.get(key, key) for key in fields}
        if (not all(isinstance(name, str) for name in names.values())
                or len(set(names.values())) != len(names)):
            raise ValueError(f"{role}: expected distinct CSV column names")
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        header = reader.fieldnames or []
        if len(header) != len(set(header)):
            raise ValueError(f"{role}: duplicate column name")
        factors = {}
        for field, conversions in fields.items():
            name = names[field]
            if name not in header:
                raise ValueError(f"{role}: missing column {name!r}")
            unit = units.get(name)
            if not isinstance(unit, str) or unit not in conversions:
                raise ValueError(f"{role}_metadata: unsupported unit {unit!r} for {name}")
            factors[field] = conversions[unit]
        result = {field: [] for field in fields}
        status = aliases.get("status", "status")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{role}: malformed row at line {reader.line_num}")
            if status in row and row[status] != "success":
                raise ValueError(f"{role}: status {row[status]!r} at line {reader.line_num}")
            for field, name in names.items():
                try:
                    value = float(row[name]) * factors[field]
                    if not allow_nonfinite and not math.isfinite(value):
                        raise ValueError
                except ValueError:
                    raise ValueError(f"{role}: invalid {name} at line {reader.line_num}") from None
                result[field].append(value)
        if validate_history and (len(result["s"]) < 2 or any(b <= a for a, b in zip(result["s"], result["s"][1:]))):
            raise ValueError(f"{role}: need at least two rows with strictly increasing path length s")
        self.sources[role].setdefault("columns", {}).update(names)
        return result
