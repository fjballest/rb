"""
csv_mapper.py

Reusable utilities for mapping typed Python objects to/from CSV files.

Features:
- Type-driven conversion via annotations
- Optional fields support
- Empty value handling
- Date & time format inference
- Enum support
- Boolean support
- Row-level error collection
- Round-trip CSV writing
"""

import csv
import os
from dataclasses import fields, is_dataclass, MISSING
from datetime import datetime, date, time
from typing import get_origin, get_args, Union, List, Tuple, Type, Set
from enum import Enum

SET_SEPARATOR = ";"

CSV_SEP = ";"

# =========================
# Type helpers
# =========================

def is_optional(t):
	return get_origin(t) is Union and type(None) in get_args(t)


def unwrap_optional(t):
	return next(arg for arg in get_args(t) if arg is not type(None))


def is_string_set(t):
	return get_origin(t) is set and get_args(t) == (str,)

def is_string_list(t):
	return get_origin(t) is list and get_args(t) == (str,)


# noinspection PyDataclass
def get_field_types(cls: Type) -> dict:
	if is_dataclass(cls):
		return {f.name: f.type for f in fields(cls)}
	return cls.__annotations__


def get_defaulted(cls: Type) -> set:
	"""names of the dataclass fields that have a default value"""
	if not is_dataclass(cls):
		return set()
	return {f.name for f in fields(cls)
		if f.default is not MISSING or f.default_factory is not MISSING}


# =========================
# Parsing helpers
# =========================

_DATE_FORMATS = (
	"%Y-%m-%d",
	"%d/%m/%Y",
	"%m/%d/%Y",
)

_TIME_FORMATS = (
	"%H:%M:%S",
	"%H:%M",
)


def parse_date(value: str) -> date:
	for fmt in _DATE_FORMATS:
		try:
			return datetime.strptime(value, fmt).date()
		except ValueError:
			pass
	raise ValueError(f"Invalid date format: '{value}'")


def parse_time(value: str) -> time:
	for fmt in _TIME_FORMATS:
		try:
			return datetime.strptime(value, fmt).time()
		except ValueError:
			pass
	raise ValueError(f"Invalid time format: '{value}'")


def parse_string_set(value: str) -> Set[str]:
	if value == "":
		return set()
	return {v.strip() for v in value.split(SET_SEPARATOR) if v.strip()}

def parse_string_list(value: str) -> List[str]:
	if value == "":
		return list()
	return [v.strip() for v in value.split(SET_SEPARATOR) if v.strip()]

def convert_value(value: str, target_type):
	if value == "" or value is None:
		return None

	# ---- bool ----
	if target_type is bool:
		v = value.strip().lower()
		if v in ("true", "1", "yes", "y", "t"):
			return True
		if v in ("false", "0", "no", "n", "f"):
			return False
		raise ValueError(f"Invalid boolean: '{value}'")

	# ---- enum ----
	if isinstance(target_type, type) and issubclass(target_type, Enum):
		try:
			if value in target_type.__members__:
				return target_type[value]
			return target_type(value)
		except Exception:
			valid = ", ".join(e.name for e in target_type)
			raise ValueError(f"Invalid enum value '{value}'. Valid: {valid}")

	# ---- set[str] ----
	if is_string_set(target_type):
		return parse_string_set(value)
	# ---- list[str] ----
	if is_string_list(target_type):
		return parse_string_list(value)

	# ---- primitives ----
	if target_type is int:
		return int(value)
	if target_type is float:
		return float(value.replace("€",""))
	if target_type is str:
		return value
	if target_type is date:
		return parse_date(value)
	if target_type is time:
		return parse_time(value)

	raise TypeError(f"Unsupported type: {target_type}")


# =========================
# CSV → Objects
# =========================

def load_objects_from_csv(
	csv_path: str,
	cls: Type,
	renames: dict[str,str] = None
) -> Tuple[List[object], List[dict]]:
	"""
	Returns (objects, errors)

	errors: [
		{
			"row": int,
			"errors": [str, ...],
			"data": original_row_dict
		}
	]
	"""
	objects = []
	errors = []

	field_types = get_field_types(cls)
	defaulted = get_defaulted(cls)

	with open(csv_path, newline="", encoding="utf-8") as f:
		reader = csv.DictReader(f, delimiter=CSV_SEP)

		for row_num, row in enumerate(reader, start=2):
			kwargs = {}
			row_errors = []

			for name, field_type in field_types.items():
				raw = (row.get(name) or row.get(name.upper()) or "").strip()
				if raw == "":
					if renames is not None and name in renames:
						v = renames[name]
						raw = (row.get(v) or row.get(v.upper()) or "").strip()
				try:
					if is_optional(field_type):
						inner = unwrap_optional(field_type)
						kwargs[name] = None if raw == "" else convert_value(raw, inner)
					else:
						if raw == "":
							if name in defaulted:
								continue	# an empty cell takes the field default
							raise ValueError("Required value missing")
						kwargs[name] = convert_value(raw, field_type)
				except Exception as e:
					row_errors.append(f"{name}: {e}")

			if row_errors:
				errors.append({
					"row": row_num,
					"errors": row_errors,
					"data": row
				})
			else:
				objects.append(cls(**kwargs))

	return objects, errors


# =========================
# Objects → CSV
# =========================

def format_value(value) -> str:
	if value is None:
		return ""

	if isinstance(value, bool):
		return "true" if value else "false"

	if isinstance(value, Enum):
		return value.name

	if isinstance(value, date):
		return value.isoformat()

	if isinstance(value, time):
		return value.strftime("%H:%M")

	if isinstance(value, set):
		return SET_SEPARATOR.join(sorted(value))

	if isinstance(value, list):
		return SET_SEPARATOR.join(value)

	return str(value)


def object_rows(objects, cls, skip=None) -> list[dict[str, str]]:
	"""the rows write_objects_to_csv writes for objects, as dicts
	of field name to the text written"""
	skip = skip or set()
	names = [n for n in get_field_types(cls) if n not in skip]
	return [{n: format_value(getattr(o, n)) for n in names} for o in objects]


def write_objects_to_csv(
	csv_path: str,
	objects: List[object],
	cls: Type,
	renames: dict[str,str] = None,
	skip: set[str] = None
):
	if skip is None:
		skip = set([])
	field_names = list(get_field_types(cls).keys())
	r = [x for x in field_names if not x in skip]
	field_names = r

	# write a temp file next to the target and rename it over the target,
	# so a crash or a full disk never leaves a half written CSV behind
	tmp_path = csv_path + ".tmp"
	try:
		with open(tmp_path, "w", newline="", encoding="utf-8") as f:
			_write_rows(f, objects, field_names, renames)
			f.flush()
			os.fsync(f.fileno())
		os.replace(tmp_path, csv_path)
	finally:
		if os.path.exists(tmp_path):
			os.remove(tmp_path)


def _write_rows(f, objects, field_names, renames):
	hdrnames = [n.upper() for n in field_names]
	if renames is not None:
		hdrnames = [name for name in field_names]
		for i, n in enumerate(hdrnames):
			if n in renames:
				hdrnames[i] = renames[n]
			hdrnames[i] = hdrnames[i].upper()

	writer = csv.DictWriter(f, fieldnames=hdrnames, delimiter=CSV_SEP)
	writer.writeheader()
	if not objects:
		return
	writer = csv.DictWriter(f, fieldnames=field_names,
		quotechar='"',
		quoting = csv.QUOTE_ALL,
		delimiter=CSV_SEP)
	for obj in objects:
		writer.writerow({
			name: format_value(getattr(obj, name))
			for name in field_names
		})
