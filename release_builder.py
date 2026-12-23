"""Make a portable review bundle from a frozen, preapproved staging tree.

No network service, installation policy, or automatic publication is included.
"""
import argparse
import contextlib
import hashlib
import json
import os
import stat
import tarfile
import tempfile
import unicodedata
from pathlib import Path

ENTRY_LIMIT = 10_000
FILE_LIMIT = 128 * 1024 * 1024
PAYLOAD_LIMIT = 512 * 1024 * 1024
BLOCK = 1024 * 1024
MANIFEST_LIMIT = 8 * BLOCK


class PublishError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise PublishError(message)


def included(name):
    # Reject the entire bundle if anything in the staging area is unexpected.
    return (name and not name.startswith((".", "~", "@", "#"))
            and not name.casefold().endswith((".lnk", ".url", ".tmp"))
            and name.casefold() not in {"thumbs.db", "desktop.ini"})


def validated_parts(path, approved):
    parts = path.split("/")
    require(parts[0] in approved and all(included(part) and part == part.strip() and not part.endswith(".")
            and len(part.encode("utf-8")) <= 255 and not any(unicodedata.category(c).startswith("C") for c in part)
            for part in parts) and len(parts) <= 32 and len(path.encode("utf-8")) <= 960,
            "path outside the approved set or excluded by policy")
    require(not any(part in {"", ".", ".."} or "\\" in part or ":" in part
                    or any(ord(character) < 32 or ord(character) == 127 for character in part)
                    for part in parts), "unsafe path component")
    path.encode("utf-8")
    return parts


def normalized(path):
    return unicodedata.normalize("NFC", path).casefold()


def is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0)
                                             & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def stamp(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns, info.st_nlink)


def source_inventory(source, approved):
    root = source.lstat()
    require(stat.S_ISDIR(root.st_mode) and not is_link(root), "source is not a real directory")
    inventory = {"": stamp(root)}
    seen = set()
    total = 0

    def walk(path, relative):
        nonlocal total
        validated_parts(relative, approved)
        key = normalized(relative)
        require(key not in seen, "case or Unicode filename collision")
        seen.add(key)
        before = path.lstat()
        require(not is_link(before), "links are not accepted")
        require(root.st_dev == before.st_dev, "a folder crosses filesystems")
        directory = stat.S_ISDIR(before.st_mode)
        require(directory or (stat.S_ISREG(before.st_mode) and before.st_nlink == 1),
                "a folder contains a link or unsupported file type")
        require(len(seen) <= ENTRY_LIMIT, "entry limit exceeded")
        if not directory:
            total += before.st_size
            require(before.st_size <= FILE_LIMIT and total <= PAYLOAD_LIMIT, "file size limit exceeded")
        inventory[relative] = stamp(before)
        if directory:
            for child in sorted(path.iterdir(), key=lambda item: item.name):
                require(included(child.name), "unexpected file, review the staged copy")
                walk(child, f"{relative}/{child.name}")
            require(stamp(path.lstat()) == stamp(before), "source directory changed during scan")

    cases = set(approved)
    require({item.name for item in source.iterdir()} == cases, "staged scope differs from policy")
    for case in sorted(cases):
        path = source / case
        require(path.exists() and stat.S_ISDIR(path.lstat().st_mode),
                "at least one approved directory is missing or invalid")
        walk(path, case)
    require(stamp(source.lstat()) == inventory[""], "source root changed during scan")
    return inventory


@contextlib.contextmanager
def regular_file(path):
    options = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_CLOEXEC", 0)
    options |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    prior = path.lstat()
    require(not is_link(prior) and stat.S_ISREG(prior.st_mode) and prior.st_nlink == 1,
            "input is a link or is not a regular file")
    with os.fdopen(os.open(path, options), "rb") as stream:
        before = stamp(os.fstat(stream.fileno()))
        require(before == stamp(prior), "input changed before it could be read")
        yield stream, before
        require(before == stamp(os.fstat(stream.fileno())) == stamp(path.lstat()),
                "input changed while it was being read")


class HashReader:
    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()

    def read(self, size):
        data = self.stream.read(size)
        self.digest.update(data)
        return data


def json_bytes(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def tar_header(name, kind, size=0):
    info = tarfile.TarInfo(name)
    info.type = kind
    info.size = size
    info.mode = 0o750 if kind == tarfile.DIRTYPE else 0o640
    return info


def sync_dir(path):
    if os.name == "nt":
        return
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def build(source, output, *, approved):
    import io

    require(not is_link(source.lstat()), "expected a plain staging directory")
    source = source.resolve(strict=True)
    require(approved and len({normalized(p) for p in approved}) == len(approved),
            "an explicit list of distinct directories is required")
    for folder in approved:
        require(len(validated_parts(folder, approved)) == 1, "expected top-level names")
    approved = set(approved)
    inventory = source_inventory(source, approved)
    output_dir = output
    require(not output_dir.resolve().is_relative_to(source), "output is inside the source tree")
    output_dir.mkdir(parents=True, exist_ok=True)
    files, directories = {}, []
    with tempfile.TemporaryDirectory(prefix=".refresh-build-", dir=output_dir) as temporary:
        candidate = Path(temporary) / "bundle.tar"
        with candidate.open("xb") as stream:
            os.chmod(candidate, 0o600)
            with tarfile.open(fileobj=stream, mode="w", format=tarfile.PAX_FORMAT) as archive:
                for path, metadata in inventory.items():
                    if not path:
                        continue
                    if stat.S_ISDIR(metadata[2]):
                        archive.addfile(tar_header(f"payload/{path}", tarfile.DIRTYPE))
                        directories.append(path)
                        continue
                    with regular_file(source / path) as (source_file, version):
                        require(version == metadata, "source changed before archiving")
                        hashed = HashReader(source_file)
                        archive.addfile(tar_header(f"payload/{path}", tarfile.REGTYPE, metadata[3]), hashed)
                        files[path] = [metadata[3], hashed.digest.hexdigest()]
                require(source_inventory(source, approved) == inventory, "source changed during archiving")
                manifest = json_bytes({"version": 1, "approved": sorted(approved), "directories": sorted(directories), "files": files})
                require(len(manifest) <= MANIFEST_LIMIT, "manifest is too large")
                archive.addfile(tar_header("manifest.json", tarfile.REGTYPE, len(manifest)), io.BytesIO(manifest))
            stream.flush()
            os.fsync(stream.fileno())

        generation = hashlib.sha256(manifest).hexdigest()
        destination = output_dir / f"review-{generation}.tar"
        # Do not overwrite an existing release or write a partial archive.
        if os.name == "nt":
            # Windows rename refuses an existing name, even on volumes without hard links.
            candidate.rename(destination)
        else:
            os.link(candidate, destination)
            candidate.unlink()
        sync_dir(output_dir)
    return destination


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("staging", type=Path)
    cli.add_argument("output_directory", type=Path)
    cli.add_argument("approved", nargs="+", help="Explicitly approved top-level folders")
    args = cli.parse_args()
    try:
        print(build(args.staging, args.output_directory, approved=args.approved))
    except (PublishError, OSError, ValueError) as error:
        cli.error(str(error))
