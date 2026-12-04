#!/usr/bin/env python3
"""Verify the two public previews and exercise their update on a clean API 35 emulator."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
from xml.etree import ElementTree

PACKAGE = "local.waarp.android.debug"
SETTING = "Локальная сеть напрямую"
APK = {
    "r5": ("0.5.0-rc.5-debug", 6, "1907d4242bf01543327a30926ac4c375a662ab871284d52e5381c1d8431dff31",
           "6513debecda587bf78fc416ea896ceb3c95fe8a5e0657f2e808f9a1857958200"),
    "r2": ("1.0.0-debug", 7, "6b88cd976e26547501d3d6da3217d7f8ef5a5b76a85a5ce5e7d5f3278a138178",
           "74a139ad12cc17d68ec355b16dbe97497adde5ad557d11681ead44bc494ff202"),
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(*args, check=True):
    return subprocess.run(args, check=check, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90)


def verified_files(directory):
    files = {}
    for name, (_, _, digest, _) in APK.items():
        path = directory / (name + ".apk")
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        require(actual == digest, f"{name}: published SHA-256 mismatch")
        files[name] = path
    return files


def verify(files, tools):
    for name, path in files.items():
        version, code, _, signer = APK[name]
        manifest = run(tools / "aapt", "dump", "badging", path).stdout
        require(f"package: name='{PACKAGE}' versionCode='{code}' versionName='{version}'" in manifest
                and "native-code: 'x86_64'" in manifest, f"{name}: package, version or ABI mismatch")
        report = run(tools / "apksigner", "verify", "--verbose", "--print-certs", path).stdout
        require(re.findall(r"^Signer #\d+ certificate SHA-256 digest: (\w+)$", report, re.M) == [signer],
                f"{name}: signer mismatch")
        require("Verified using v2 scheme (APK Signature Scheme v2): true" in report and
                "Verified using v3 scheme (APK Signature Scheme v3): false" in report and
                "Verified using v3.1 scheme (APK Signature Scheme v3.1): false" in report,
                f"{name}: missing v2-only signature evidence")
        print(f"{name}: {PACKAGE}, version {version} ({code}), x86_64, expected signer and v2-only verified", flush=True)


def adb(*args, check=True):
    return run("adb", "-s", "emulator-5554", *args, check=check)


def rectangle(attrs):
    bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", attrs["bounds"])
    require(bounds, "Unexpected control bounds")
    return tuple(map(int, bounds.groups()))


def switch_for_label(nodes, title):
    # Compose may expose the Text label and the Switch state as siblings.
    labels = [node for node in nodes if title in (node.get("content-desc"), node.get("text"))]
    switches = [node for node in nodes if node.get("checkable") == "true"]
    for label in labels:
        if label in switches:
            return label
        _, top, _, bottom = rectangle(label)
        candidates = [node for node in switches if rectangle(node)[1] <= (top + bottom) // 2 <= rectangle(node)[3]]
        if len(candidates) == 1:
            return candidates[0]
    return None


def screen_control(description, checked=None):
    deadline = time.monotonic() + 40
    path = "/data/local/tmp/waarp-public-upgrade-ui.xml"
    nodes = []
    while time.monotonic() < deadline:
        dump = adb("shell", "uiautomator", "dump", path, check=False)
        if dump.returncode == 0 and "dumped to" in dump.stdout.lower():
            root = ElementTree.fromstring(adb("exec-out", "cat", path).stdout)
            nodes = [element.attrib for element in root.iter("node") if element.get("package") == PACKAGE]
            if checked is None:
                control = next((node for node in nodes if node.get("content-desc") == description), None)
            else:
                control = switch_for_label(nodes, description)
            if control is not None and (checked is None or control.get("checked") == checked):
                return control
        time.sleep(0.5)
    # This scenario accepts an empty emulator and opens only r5 with a synthetic setting.
    # Retain visible first-party UI evidence so a menu, dialog or state mismatch is distinguishable.
    for node in nodes[:60]:
        print({key: node[key][:120] for key in ("text", "content-desc", "class", "checkable", "checked", "bounds")
               if node.get(key)}, flush=True)
    raise RuntimeError(f"Expected public UI control did not appear: {description} (checked={checked})")


def tap(attrs):
    left, top, right, bottom = rectangle(attrs)
    adb("shell", "input", "tap", str((left + right) // 2), str((top + bottom) // 2))


def open_setting(checked):
    adb("shell", "am", "force-stop", PACKAGE)
    adb("shell", "am", "start", "-W", "-n", PACKAGE + "/local.waarp.android.MainActivity")
    tap(screen_control("Настройки"))
    return screen_control(SETTING, checked)


def installed_r5():
    paths = adb("shell", "pm", "path", PACKAGE).stdout.strip().splitlines()
    require(len(paths) == 1 and re.fullmatch(r"package:/data/app/[\w/+~=.-]+/base\.apk", paths[0]),
            "Expected exactly one installed base APK")
    digest = adb("shell", "sha256sum", paths[0].removeprefix("package:")).stdout.split()[0]
    require(digest == APK["r5"][2], "Installed base APK differs from the published r5")


def check_device(files):
    props = [adb("shell", "getprop", prop).stdout.strip() for prop in
             ("ro.kernel.qemu", "ro.boot.qemu", "ro.build.version.sdk", "ro.product.cpu.abi")]
    require("1" in props[:2] and props[2:] == ["35", "x86_64"], "A disposable API 35 x86_64 emulator is required")
    require(not adb("shell", "pm", "list", "packages", PACKAGE).stdout.strip(), "A clean emulator is required")
    adb("install", files["r5"])
    tap(open_setting("true"))
    screen_control(SETTING, "false")
    adb("install", "-r", files["r5"])
    installed_r5()
    open_setting("false")
    print("Published r5 same-APK reinstall preserved the changed setting after process restart.", flush=True)
    refusal = adb("install", "-r", files["r2"], check=False)
    require(refusal.returncode != 0 and "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in refusal.stdout,
            "Android did not report the expected update identity refusal: " + refusal.stdout[:1000])
    installed_r5()
    open_setting("false")
    print(json.dumps({"api": 35, "abi": "x86_64", "package": PACKAGE, "installedR5Sha256": APK["r5"][2],
                      "sameApkReinstallPreservedSetting": True, "r2InstallResult": "INSTALL_FAILED_UPDATE_INCOMPATIBLE",
                      "r5RelaunchedWithSetting": True}, sort_keys=True), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    static = commands.add_parser("verify")
    static.add_argument("directory", type=Path)
    static.add_argument("--build-tools", type=Path, required=True)
    commands.add_parser("check-device").add_argument("directory", type=Path)
    options = parser.parse_args()
    apks = verified_files(options.directory)
    if options.command == "verify":
        verify(apks, options.build_tools)
    else:
        check_device(apks)
