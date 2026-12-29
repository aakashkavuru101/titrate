"""Checksum and geometry readers shared by the Tenryu audit and pilot."""

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pyogrio

from .pipeline import file_hash

FILES = (
    "register-2024.csv",
    "register-2025.xlsx",
    "codebook-2024.docx",
    "codebook-2025.docx",
    "plan-2024.zip",
    "plan-2025.zip",
)
REGISTER_COMPONENTS = ("整理番号_親番", "整理番号_枝番")
MAP_COMPONENTS = ("整理番号_", "整理番号1")


def composite_key(key, parent, branch):
    if any(value is None for value in (key, parent, branch)):
        return None
    parts = tuple(str(value).strip() for value in (key, parent, branch))
    return parts if all(parts) else None


def verified_checksums(root):
    lines = (root / "SHA256SUMS").read_text().splitlines()
    declared = {
        name.removeprefix("./"): digest
        for digest, name in (line.split(maxsplit=1) for line in lines)
    }
    actual = {name: file_hash(root / name) for name in FILES}
    if actual != declared:
        raise ValueError("sample files do not match the staged checksums")
    return actual


def planning_map(path):
    with ZipFile(path) as archive, TemporaryDirectory(prefix="titrate-plan-") as directory:
        # Extract only required shapefile components to fixed local names. Older archives
        # do not declare the filename encoding and the newer release nests the components.
        parts = {}
        for member in archive.namelist():
            extension = Path(member).suffix.lower()
            if extension in {".shp", ".shx", ".dbf", ".prj"}:
                if extension in parts:
                    raise ValueError(f"ambiguous shapefile component {extension} in {path.name}")
                parts[extension] = member
        if parts.keys() != {".shp", ".shx", ".dbf", ".prj"}:
            raise ValueError(f"missing shapefile components in {path.name}")
        if len({Path(name).with_suffix("") for name in parts.values()}) != 1:
            raise ValueError(f"shapefile component names disagree in {path.name}")
        for extension, member in parts.items():
            with (
                archive.open(member) as source,
                (Path(directory) / f"plan{extension}").open("wb") as target,
            ):
                shutil.copyfileobj(source, target)
        return pyogrio.read_dataframe(
            Path(directory) / "plan.shp", columns=["KEY1", *MAP_COMPONENTS], encoding="CP932"
        )
