#!/usr/bin/env python3
"""Audit the three Android Cronet archives offline and optionally compare GN build outputs."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import runpy
import sys
import zipfile


ROOT = Path(__file__).resolve().parents[3]
ABIS = {
    "arm64-v8a": ("arm64", "arm64"),
    "armeabi-v7a": ("arm", "arm"),
    "x86_64": ("amd64", "x64"),
}
MODULE = "github.com/sagernet/cronet-go/lib/android_"
go_buildinfo = runpy.run_path(str(ROOT / "scripts/android-native-notices.py"))["go_buildinfo"]


def sha256(stream):
    digest = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        digest.update(chunk)
    return digest.hexdigest()


def reference(archive_path, module, version, expected_h1):
    """Confirm the full Go directory hash before using the archive member as a reference."""
    prefix = f"{module}@{version}/"
    digest = hashlib.sha256()
    native = None
    with zipfile.ZipFile(archive_path) as archive:
        files = sorted((entry for entry in archive.infolist() if not entry.is_dir()), key=lambda entry: entry.filename)
        if sum(entry.file_size for entry in files) > 512 * 1024 * 1024:
            raise ValueError(f"{module}: oversized Go module ZIP")
        for entry in files:
            if not entry.filename.startswith(prefix) or "\n" in entry.filename:
                raise ValueError(f"{module}: invalid Go module ZIP path")
            with archive.open(entry) as stream:
                member_sha = sha256(stream)
            digest.update(f"{member_sha}  {entry.filename}\n".encode())
            if entry.filename == prefix + "libcronet.a":
                native = {"bytes": entry.file_size, "sha256": member_sha}
    actual_h1 = "h1:" + base64.b64encode(digest.digest()).decode()
    if actual_h1 != expected_h1 or native is None:
        raise ValueError(f"{module}: module differs from embedded build info or libcronet.a missing")
    return native


def audit(aar, cache, gn_out, selected_abi=None):
    pin = json.loads((ROOT / "android/app/src/main/res/raw/engine_integrity.json").read_text())
    if set(pin["packagedAbis"]) != set(ABIS):
        raise ValueError("Update the ABI mapping to cover the current engine")
    with aar.open("rb") as stream:
        if sha256(stream) != pin["sha256"]:
            raise ValueError("Reference AAR differs from engine_integrity.json")
    results = {}
    with zipfile.ZipFile(aar) as archive:
        for abi, (arch, cpu) in ABIS.items():
            if selected_abi is not None and abi != selected_abi:
                continue
            _, info = go_buildinfo(archive.read(f"jni/{abi}/libbox.so"))
            module = MODULE + arch
            deps = [line.split("\t") for line in info.splitlines() if line.startswith("dep\t" + MODULE)]
            if len(deps) != 1 or len(deps[0]) != 4 or deps[0][1] != module:
                raise ValueError(f"{abi}: expected exactly one architecture-specific Cronet dependency")
            _, _, version, expected_h1 = deps[0]
            module_zip = cache / "cache/download" / module / "@v" / (version + ".zip")
            published = reference(module_zip, module, version, expected_h1)
            result = {"module": module, "version": version, "h1": expected_h1, "publishedArchive": published}
            if gn_out is not None:
                built = gn_out / f"cronet-android-{cpu}/obj/components/cronet/libcronet_static.a"
                with built.open("rb") as stream:
                    built_sha = sha256(stream)
                result.update(candidateSha256=built_sha, sameArchiveBytes=built_sha == published["sha256"])
            results[abi] = result
    return {"aarSha256": pin["sha256"], "abis": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module-cache", type=Path, required=True, help="Go module cache (go env GOMODCACHE)")
    parser.add_argument("--aar", type=Path, default=ROOT / "android/app/libs/libbox.aar")
    parser.add_argument("--gn-out", type=Path, help="compare all three naiveproxy/src/out build outputs")
    parser.add_argument("--abi", choices=tuple(ABIS), help="limit a matrix worker to its one built ABI")
    args = parser.parse_args()
    try:
        report = audit(args.aar, args.module_cache, args.gn_out, args.abi)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        parser.exit(1, f"Cronet audit failed: {error}\n")
    print(json.dumps(report, indent=2))
    return int(any(entry.get("sameArchiveBytes") is False for entry in report["abis"].values()))


if __name__ == "__main__":
    sys.exit(main())
