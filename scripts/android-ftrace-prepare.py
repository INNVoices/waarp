#!/usr/bin/env python3
"""Prepare a private tracefs instance for the reviewed 16 KiB disposable AVD.

The host/global tracefs instance is observational only and is never resized or
reconfigured. A fresh, random instance is created, its own event state is proven
idle, and only its own sub-buffer geometry may be changed. Perfetto is directed
to that exact instance through FtraceConfig.instance_name. The instance lives
only for the lifetime of the explicitly disposable emulator.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import secrets
import subprocess

COMMAND_TIMEOUT_SECONDS = 10
TOTAL_TIMEOUT_SECONDS = 60
OUTPUT_LIMIT = 64 * 1024
TRACEFS_ROOTS = ("/sys/kernel/tracing", "/sys/kernel/debug/tracing")
SCHEDULER_EVENTS = ("sched/sched_switch", "sched/sched_wakeup", "sched/sched_wakeup_new")
REPORT_NAME = "ftrace-preparation.json"


def require(value, message):
    if not value:
        raise ValueError(message)


def number(value, label):
    require(re.fullmatch(r"[0-9]+", value) is not None, f"Missing numeric {label}")
    return int(value)


def service_state(raw):
    """Read bounded TracingServiceState v24+ fields, not a text/grep heuristic."""
    require(isinstance(raw, bytes) and 0 < len(raw) < OUTPUT_LIMIT, "Missing bounded Perfetto service-state bytes")
    at = 0
    values = {}
    sessions = 0

    def varint():
        nonlocal at
        value = 0
        for shift in range(0, 70, 7):
            require(at < len(raw), "Truncated service-state varint")
            byte = raw[at]; at += 1
            require(shift < 63 or byte <= 1, "Overflowing service-state varint")
            value |= (byte & 127) << shift
            if byte < 128:
                return value
        raise ValueError("Invalid service-state varint")

    while at < len(raw):
        tag = varint()
        field, wire = tag >> 3, tag & 7
        require(field > 0, "Invalid service-state field")
        if wire == 0:
            value = varint()
        else:
            length = varint() if wire == 2 else 8 if wire == 1 else 4 if wire == 5 else -1
            require(0 <= length <= len(raw) - at, "Truncated or unsupported service-state field")
            value = raw[at:at + length]; at += length
        if field in (3, 4, 7):
            require(wire == 0 and field not in values, "Ambiguous service-state counter")
            values[field] = value
        elif field == 6:
            require(wire == 2, "Invalid tracing-session entry")
            sessions += 1
    require(values.get(7) == 1, "Perfetto does not prove support for listing active sessions")
    result = {"supportsTracingSessions": True, "numSessions": values.get(3, 0),
              "numSessionsStarted": values.get(4, 0), "listedSessions": sessions}
    require(result["numSessions"] == result["numSessionsStarted"] == result["listedSessions"] == 0,
            "A Perfetto session is active or armed; refusing tracefs instance preparation")
    return result


_IMAGE_SPEC = importlib.util.spec_from_file_location("android_emulator_image", Path(__file__).with_name("android-emulator-image.py"))
IMAGE = importlib.util.module_from_spec(_IMAGE_SPEC)
_IMAGE_SPEC.loader.exec_module(IMAGE)
AdbRecorder = IMAGE.AdbRecorder


def _instance_path(root, name):
    require(root in TRACEFS_ROOTS and re.fullmatch(r"waarp_ci_[0-9a-f]{16}", name or "") is not None,
            "Unallowlisted tracefs instance identity")
    return root + "/instances/" + name


def command_plan(proof):
    plan = [("qemu", "getprop ro.kernel.qemu", 0), ("build-type", "getprop ro.build.type", 0),
            ("observer-uid", "id -u", 0), ("page-size-before", "getconf PAGE_SIZE", 0),
            ("sdk", "getprop ro.build.version.sdk", 0), ("abi", "getprop ro.product.cpu.abi", 0),
            ("kernel", "uname -r", 0)]
    if not proof["applicable"]:
        return plan
    root = proof["tracefsRoot"]
    path = proof["instancePath"]
    for index, candidate in enumerate(TRACEFS_ROOTS):
        plan.append((f"tracefs-location-{index}", "test -f " + candidate + "/buffer_subbuf_size_kb",
                     0 if candidate == root else 1))
        if candidate == root:
            break
    unsupported = set(proof.get("unsupportedEvents", []))
    for label, event in zip(("available-sched-switch", "available-sched-wakeup", "available-sched-wakeup-new"), SCHEDULER_EVENTS):
        plan.append((label, "grep -Fx '" + event + "' " + root + "/available_events", 1 if event in unsupported else 0))
    if proof.get("tracefsSupported") is False:
        return plan
    plan.extend([
        ("global-subbuffer-before", "cat " + root + "/buffer_subbuf_size_kb", 0),
        ("global-tracing-on", "cat " + root + "/tracing_on", 0),
        ("global-current-tracer", "cat " + root + "/current_tracer", 0),
        ("global-events-enabled", "cat " + root + "/events/enable", 0),
        ("perfetto-service-state", "perfetto --query-raw", 0),
        ("perfetto-clients", "pidof perfetto", 1),
        ("atrace-user", "getprop debug.atrace.user_initiated", 0),
        ("atrace-tags", "getprop debug.atrace.tags.enableflags", 0),
        ("atrace-apps", "getprop debug.atrace.app_number", 0),
        ("atrace-clients", "pidof atrace", 1),
        ("instance-create", "mkdir " + path, 0),
        ("instance-subbuffer-before", "cat " + path + "/buffer_subbuf_size_kb", 0),
        ("instance-tracing-on", "cat " + path + "/tracing_on", 0),
        ("instance-current-tracer", "cat " + path + "/current_tracer", 0),
        ("instance-events-enabled", "cat " + path + "/events/enable", 0),
    ])
    if proof["instanceBefore"]["eventsEnabled"] != "0":
        plan.append(("instance-events-disable", "printf '%s\\n' 0 > " + path + "/events/enable", 0))
    plan.append(("instance-events-disabled", "cat " + path + "/events/enable", 0))
    if proof["instanceSubBufferBeforeKb"] == 4:
        plan.append(("instance-subbuffer-write", "printf '%s\\n' 16 > " + path + "/buffer_subbuf_size_kb", 0))
    plan.extend([
        ("instance-subbuffer-after", "cat " + path + "/buffer_subbuf_size_kb", 0),
        ("page-size-after", "getconf PAGE_SIZE", 0),
        ("global-subbuffer-after", "cat " + root + "/buffer_subbuf_size_kb", 0),
        ("global-tracing-on-after", "cat " + root + "/tracing_on", 0),
        ("global-current-tracer-after", "cat " + root + "/current_tracer", 0),
        ("global-events-enabled-after", "cat " + root + "/events/enable", 0),
    ])
    return plan


def prepare(prefix, report_path, expected_page_size, disposable_emulator, recorder=None, *, allow_missing_events=False):
    require(disposable_emulator is True, "Explicit disposable-emulator ownership is required")
    require(expected_page_size in (4096, 16384), "Unexpected expected page size")
    require(len(prefix) == 3 and Path(prefix[0]).name == "adb" and prefix[1] == "-s"
            and re.fullmatch(r"emulator-[0-9]+", prefix[2]), "Select an explicit owned emulator ADB serial")
    require(not report_path.exists(), "Keep prior ftrace preparation evidence; output already exists")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    record = {"schemaVersion": 2, "checkedAtUtc": datetime.now(timezone.utc).isoformat(), "passed": False,
              "scope": "Private tracefs instance on the reviewed SDK 36 / full 36.1 r4 disposable AVD; global tracefs is read-only.",
              "expectedPageSize": expected_page_size, "explicitDisposableOwnership": True,
              "commandTimeoutSeconds": COMMAND_TIMEOUT_SECONDS, "totalTimeoutSeconds": TOTAL_TIMEOUT_SECONDS,
              "perStreamOutputLimitBytes": OUTPUT_LIMIT, "mutationAttempted": False, "mutated": False,
              "globalMutationAttempted": False, "globalMutated": False, "pageSizeChanged": False,
              "instanceCreated": False, "geometryMutationAttempted": False, "commands": []}
    execute = recorder
    try:
        record["imageProof"] = IMAGE.validate_report(report_path.parent / "emulator-image.json", expected_page_size)
        require(record["imageProof"]["serial"] == prefix[2], "Image and ftrace evidence target different emulator serials")
        if execute is None:
            execute = AdbRecorder(prefix, report_path.parent / "ftrace-preparation-commands")

        def read(name, command):
            code, text = execute(name, command)
            require(code == 0, "Preparation read failed: " + name)
            return text

        def read_optional(name, command, expected_exit):
            code, text = execute(name, command, allow_failure=True)
            # pidof returns 0 with one or more PIDs when a client is present,
            # and the documented absent status (1) when no process exists.
            require(code in (0, expected_exit), "Preparation process-state probe returned an unexpected exit: " + name)
            return text

        device = record["device"] = {}
        device["qemu"] = read("qemu", "getprop ro.kernel.qemu")
        device["buildType"] = read("build-type", "getprop ro.build.type")
        require(device["qemu"] == "1" and device["buildType"] in ("userdebug", "eng"),
                "Refusing trace preparation on a physical or non-userdebug device")
        device["observerUid"] = number(read("observer-uid", "id -u"), "observer UID")
        require(device["observerUid"] == 0, "Use the already established disposable root observer")
        device["pageSize"] = number(read("page-size-before", "getconf PAGE_SIZE"), "page size")
        require(device["pageSize"] == expected_page_size, "Observed page size differs from the unchanged test matrix")
        device["sdk"] = number(read("sdk", "getprop ro.build.version.sdk"), "Android SDK")
        device["abi"] = read("abi", "getprop ro.product.cpu.abi")
        device["kernel"] = read("kernel", "uname -r")
        require(all(device[key] == record["imageProof"]["device"][key] for key in device),
                "Device identity changed between image verification and trace preparation")
        if expected_page_size == 4096:
            record.update(applicable=False, passed=True, disposition="4 KiB guest: no tracefs instance or mutation")
            return record

        require(device["sdk"] == 36 and device["abi"] == "x86_64",
                "The isolated 16 KiB tracefs instance is scoped to the API 36 x86_64 CI gate")
        record["applicable"] = True
        root = None
        for index, candidate in enumerate(TRACEFS_ROOTS):
            code, _ = execute(f"tracefs-location-{index}", "test -f " + candidate + "/buffer_subbuf_size_kb", allow_failure=True)
            if code == 0:
                root = candidate
                break
            require(code == 1, "Unable to inspect the allowlisted tracefs geometry control")
        require(root is not None, "This image has no supported tracefs geometry control")
        record["tracefsRoot"] = root
        record["ftraceEvents"] = list(SCHEDULER_EVENTS)
        missing_events = []
        for label, event in zip(("available-sched-switch", "available-sched-wakeup", "available-sched-wakeup-new"), SCHEDULER_EVENTS):
            code, output = execute(label, "grep -Fx '" + event + "' " + root + "/available_events", allow_failure=True)
            require((code == 0 and output == event) or (code == 1 and output == ""),
                    "Could not reliably inspect scheduler ftrace event availability: " + event)
            if code != 0:
                missing_events.append(event)
        record["tracefsSupported"] = not missing_events
        record["unsupportedEvents"] = missing_events
        if missing_events:
            require(allow_missing_events, "Required scheduler ftrace event is unavailable: " + missing_events[0])
            record.update(passed=True, disposition="Scheduler ftrace events unavailable in this kernel; functional VPN acceptance may continue without performance-trace claims")
            return record

        # The global instance is never modified. Its event-enable bitmap may
        # contain the image's boot-time bpf_trace_printk event even with no
        # active recording. Record it before/after rather than disabling it.
        global_before = record["globalBefore"] = {
            "subBufferKb": number(read("global-subbuffer-before", "cat " + root + "/buffer_subbuf_size_kb"), "global sub-buffer size"),
            "tracingOn": read("global-tracing-on", "cat " + root + "/tracing_on"),
            "currentTracer": read("global-current-tracer", "cat " + root + "/current_tracer"),
            "eventsEnabled": read("global-events-enabled", "cat " + root + "/events/enable"),
        }
        require(global_before["tracingOn"] in ("0", "1") and global_before["currentTracer"] == "nop",
                "The global tracefs instance has an active tracer; refusing to proceed")
        code, raw = execute("perfetto-service-state", "perfetto --query-raw", binary=True)
        require(code == 0, "Could not query root Perfetto service state")
        record["perfettoServiceState"] = service_state(raw)
        record["perfettoClientPids"] = read_optional("perfetto-clients", "pidof perfetto", 1)
        record["atraceUserInitiated"] = read("atrace-user", "getprop debug.atrace.user_initiated")
        record["atraceTags"] = read("atrace-tags", "getprop debug.atrace.tags.enableflags")
        record["atraceApps"] = read("atrace-apps", "getprop debug.atrace.app_number")
        record["atraceClientPids"] = read_optional("atrace-clients", "pidof atrace", 1)
        require(not record["perfettoClientPids"],
                "A global Perfetto client is active; refusing to create a trace instance")
        require(not record["atraceClientPids"] and
                all(record[key] in ("", "0") for key in ("atraceUserInitiated", "atraceTags", "atraceApps")),
                "A legacy atrace client is active; refusing to create a trace instance")

        name = "waarp_ci_" + secrets.token_hex(8)
        path = _instance_path(root, name)
        record["instanceName"], record["instancePath"] = name, path
        record["mutationAttempted"] = True
        code, output = execute("instance-create", "mkdir " + path)
        require(code == 0 and output == "", "Could not create the unique private tracefs instance")
        record["instanceCreated"] = True
        instance_before = record["instanceBefore"] = {
            "subBufferKb": number(read("instance-subbuffer-before", "cat " + path + "/buffer_subbuf_size_kb"), "instance sub-buffer size"),
            "tracingOn": read("instance-tracing-on", "cat " + path + "/tracing_on"),
            "currentTracer": read("instance-current-tracer", "cat " + path + "/current_tracer"),
            "eventsEnabled": read("instance-events-enabled", "cat " + path + "/events/enable"),
        }
        require(instance_before["subBufferKb"] in (4, 16), "Unexpected private-instance geometry; do not guess")
        require(instance_before["tracingOn"] == "0" and instance_before["currentTracer"] == "nop",
                "The private tracefs instance is not empty and idle")
        require(instance_before["eventsEnabled"] in ("0", "X"),
                "The newly created private tracefs instance is recording or has an unknown event state")
        record["instanceEventsMutationAttempted"] = instance_before["eventsEnabled"] != "0"
        record["instanceEventsMutated"] = False
        if record["instanceEventsMutationAttempted"]:
            code, output = execute("instance-events-disable",
                                   "printf '%s\\n' 0 > " + path + "/events/enable")
            require(code == 0 and output == "", "Could not disable inherited events in the private tracefs instance")
            record["instanceEventsMutated"] = True
        record["instanceEventsAfterDisable"] = read("instance-events-disabled", "cat " + path + "/events/enable")
        require(record["instanceEventsAfterDisable"] == "0", "Private tracefs events were not disabled before resize")
        record["geometryMutationAttempted"] = instance_before["subBufferKb"] == 4
        record["geometryMutated"] = False
        if record["geometryMutationAttempted"]:
            code, output = execute("instance-subbuffer-write",
                                   "printf '%s\\n' 16 > " + path + "/buffer_subbuf_size_kb")
            require(code == 0 and output == "", "Private tracefs sub-buffer write failed")
            record["geometryMutated"] = True
        record["mutated"] = record["instanceEventsMutated"] or record["geometryMutated"]
        record["instanceSubBufferBeforeKb"] = instance_before["subBufferKb"]
        record["instanceSubBufferAfterKb"] = number(read("instance-subbuffer-after", "cat " + path + "/buffer_subbuf_size_kb"),
                                                       "private sub-buffer readback")
        require(record["instanceSubBufferAfterKb"] == 16, "Private tracefs instance is not exactly 16 KiB")
        record["pageSizeAfter"] = number(read("page-size-after", "getconf PAGE_SIZE"), "page-size readback")
        require(record["pageSizeAfter"] == expected_page_size, "PAGE_SIZE changed unexpectedly")
        global_after = record["globalAfter"] = {
            "subBufferKb": number(read("global-subbuffer-after", "cat " + root + "/buffer_subbuf_size_kb"), "global sub-buffer readback"),
            "tracingOn": read("global-tracing-on-after", "cat " + root + "/tracing_on"),
            "currentTracer": read("global-current-tracer-after", "cat " + root + "/current_tracer"),
            "eventsEnabled": read("global-events-enabled-after", "cat " + root + "/events/enable"),
        }
        require(global_after == global_before, "Global tracefs geometry or recording state changed")
        record.update(passed=True, disposition="Private tracefs instance prepared; global tracefs remained byte-for-byte unchanged",
                      globalMutationAttempted=False, globalMutated=False)
        return record
    except (OSError, ValueError, subprocess.SubprocessError) as failure:
        record["error"] = str(failure)[:1000]
        raise
    finally:
        record["commands"] = getattr(execute, "records", [])
        with report_path.open("x", encoding="utf-8") as output:
            json.dump(record, output, indent=2, allow_nan=False)
            output.write("\n")


def validate_report(path, expected_page_size):
    require(path.is_file() and 0 < path.stat().st_size <= 256 * 1024, "Missing or oversized ftrace preparation proof")
    raw = path.read_bytes()
    proof = json.loads(raw)
    device = proof["device"]
    image_proof = IMAGE.validate_report(path.parent / "emulator-image.json", expected_page_size)
    require(proof["imageProof"] == image_proof
            and all(device[key] == image_proof["device"][key] for key in device),
            "Ftrace preparation differs from independently verified image provenance")
    require(proof["schemaVersion"] == 2 and proof["passed"] is True and proof["explicitDisposableOwnership"] is True
            and proof["expectedPageSize"] == device["pageSize"] == expected_page_size
            and device["qemu"] == "1" and device["buildType"] in ("userdebug", "eng")
            and device["observerUid"] == 0 and proof["pageSizeChanged"] is False
            and proof["globalMutationAttempted"] is False and proof["globalMutated"] is False,
            "Unverified or out-of-scope trace preparation")
    require(proof["commandTimeoutSeconds"] == COMMAND_TIMEOUT_SECONDS
            and proof["totalTimeoutSeconds"] == TOTAL_TIMEOUT_SECONDS
            and proof["perStreamOutputLimitBytes"] == OUTPUT_LIMIT, "Preparation bounds changed")
    if expected_page_size == 4096:
        require(proof["applicable"] is False and proof["mutationAttempted"] is False and proof["mutated"] is False
                and proof["instanceCreated"] is False, "A 4 KiB guest must not create or modify a tracefs instance")
        plan = command_plan(proof)
    else:
        require(proof["applicable"] is True and device["sdk"] == 36 and device["abi"] == "x86_64"
                and proof["ftraceEvents"] == list(SCHEDULER_EVENTS)
                and proof["tracefsRoot"] in TRACEFS_ROOTS,
                "Missing scoped API 36 tracefs identity")
        if proof.get("tracefsSupported") is False:
            missing = proof.get("unsupportedEvents")
            require(isinstance(missing, list) and missing and len(set(missing)) == len(missing)
                    and set(missing).issubset(SCHEDULER_EVENTS)
                    and proof["instanceCreated"] is False and proof["mutationAttempted"] is False
                    and proof["mutated"] is False and proof["globalMutationAttempted"] is False
                    and proof["globalMutated"] is False and proof["pageSizeChanged"] is False
                    and not proof.get("instanceName") and not proof.get("instancePath"),
                    "Unsupported tracefs receipt claims a mutation or lacks a bounded missing-event set")
        else:
            require(proof.get("tracefsSupported") is True and proof.get("unsupportedEvents") == []
                    and proof["instanceName"] == Path(proof["instancePath"]).name
                    and proof["instancePath"] == _instance_path(proof["tracefsRoot"], proof["instanceName"])
                    and proof["instanceCreated"] is True and proof["mutationAttempted"] is True
                    and proof["instanceSubBufferAfterKb"] == 16 and proof["pageSizeAfter"] == 16384
                    and proof["globalAfter"] == proof["globalBefore"],
                    "Missing private tracefs instance or global non-mutation proof")
            before = proof["instanceBefore"]
            require(before["subBufferKb"] == proof["instanceSubBufferBeforeKb"] in (4, 16)
                    and before["tracingOn"] == "0" and before["currentTracer"] == "nop"
                    and before["eventsEnabled"] in ("0", "X")
                    and proof["instanceEventsMutationAttempted"] is (before["eventsEnabled"] != "0")
                    and proof["instanceEventsMutated"] is (before["eventsEnabled"] != "0")
                    and proof["instanceEventsAfterDisable"] == "0"
                    and proof["perfettoServiceState"] == {"supportsTracingSessions": True, "numSessions": 0,
                                                          "numSessionsStarted": 0, "listedSessions": 0}
                    and proof["perfettoClientPids"] == "" and proof["atraceClientPids"] == ""
                    and all(proof[key] in ("", "0") for key in ("atraceUserInitiated", "atraceTags", "atraceApps")),
                    "The private instance was not empty or a global tracer was active")
            require(proof["geometryMutated"] is (before["subBufferKb"] == 4)
                    and proof["geometryMutationAttempted"] is (before["subBufferKb"] == 4)
                    and proof["mutated"] is (proof["instanceEventsMutated"] or proof["geometryMutated"]),
                    "Private tracefs mutations do not match the observed starting state")
        plan = command_plan(proof)
    commands = proof["commands"]
    observed, prefix = IMAGE.validate_commands(commands, path.parent / "ftrace-preparation-commands", plan,
                                               binary_names={"perfetto-service-state"})
    require(prefix[2] == image_proof["serial"], "Image and ftrace raw commands target different emulator serials")
    for name in observed:
        if name.startswith("tracefs-location-") or name in ("perfetto-clients", "atrace-clients", "instance-create",
                                                              "instance-subbuffer-write"):
            require(observed[name] == "", "Unexpected text from a preparation probe/write")
    require(observed["qemu"] == "1" and observed["build-type"] == device["buildType"]
            and observed["observer-uid"] == "0" and number(observed["page-size-before"], "raw page size") == expected_page_size
            and number(observed["sdk"], "raw SDK") == device["sdk"] and observed["abi"] == device["abi"]
            and observed["kernel"] == device["kernel"] and device["kernel"],
            "Raw device observations disagree with the preparation summary")
    if expected_page_size == 16384:
        for label, event in zip(("available-sched-switch", "available-sched-wakeup", "available-sched-wakeup-new"), SCHEDULER_EVENTS):
            require(observed[label] == ("" if event in proof.get("unsupportedEvents", []) else event),
                    "Raw scheduler event availability differs from the fixed trace capability receipt")
        if proof.get("tracefsSupported") is False:
            return {"passed": True, "supported": False, "reportSha256": hashlib.sha256(raw).hexdigest(),
                    "applicable": True, "mutated": False, "globalMutated": False, "instanceName": None,
                    "ftraceEvents": list(SCHEDULER_EVENTS), "unsupportedEvents": proof["unsupportedEvents"],
                    "pageSize": expected_page_size, "imageProof": image_proof,
                    "scope": proof["scope"] + " Performance trace unavailable; no performance claim."}
        root, instance = proof["tracefsRoot"], proof["instancePath"]
        require(number(observed["global-subbuffer-before"], "global sub-buffer") == proof["globalBefore"]["subBufferKb"]
                and observed["global-tracing-on"] == proof["globalBefore"]["tracingOn"]
                and observed["global-current-tracer"] == proof["globalBefore"]["currentTracer"]
                and observed["global-events-enabled"] == proof["globalBefore"]["eventsEnabled"]
                and number(observed["instance-subbuffer-before"], "instance sub-buffer") == proof["instanceBefore"]["subBufferKb"]
                and observed["instance-tracing-on"] == "0" and observed["instance-current-tracer"] == "nop"
                and observed["instance-events-enabled"] == proof["instanceBefore"]["eventsEnabled"]
                and observed["instance-events-disabled"] == "0"
                and number(observed["instance-subbuffer-after"], "instance readback") == 16
                and number(observed["page-size-after"], "page-size readback") == 16384
                and number(observed["global-subbuffer-after"], "global readback") == proof["globalAfter"]["subBufferKb"]
                and observed["global-tracing-on-after"] == proof["globalAfter"]["tracingOn"]
                and observed["global-current-tracer-after"] == proof["globalAfter"]["currentTracer"]
                and observed["global-events-enabled-after"] == proof["globalAfter"]["eventsEnabled"],
                "Raw private-instance or global non-mutation observations disagree")
        if proof["instanceEventsMutated"]:
            require(observed["instance-events-disable"] == "", "Unexpected private-instance event disable output")
        if proof["geometryMutated"]:
            require(observed["instance-subbuffer-write"] == "", "Unexpected private-instance geometry write output")
    return {"passed": True, "supported": proof.get("tracefsSupported", True), "reportSha256": hashlib.sha256(raw).hexdigest(), "applicable": proof["applicable"],
            "mutated": proof["mutated"], "globalMutated": False,
            "instanceName": proof.get("instanceName"), "ftraceEvents": proof.get("ftraceEvents", []),
            "subBufferBeforeKb": proof.get("instanceSubBufferBeforeKb"),
            "subBufferAfterKb": proof.get("instanceSubBufferAfterKb"), "pageSize": expected_page_size,
            "imageProof": image_proof, "scope": proof["scope"]}


def verify_instance_idle(prefix, preparation_report, postflight_report, recorder=None):
    """Prove Perfetto stopped, then disable any residual events only in our private instance."""
    proof = json.loads(preparation_report.read_text())
    record = {"schemaVersion": 1, "checkedAtUtc": datetime.now(timezone.utc).isoformat(),
              "passed": False, "applicable": bool(proof.get("applicable")),
              "instanceName": proof.get("instanceName"), "instancePath": proof.get("instancePath"),
              "commands": []}
    if not proof.get("applicable"):
        record.update(passed=True, disposition="4 KiB guest has no private tracefs instance")
        postflight_report.write_text(json.dumps(record, indent=2) + "\n")
        return record
    if proof.get("tracefsSupported") is False:
        record.update(passed=True, tracefsSupported=False,
                      disposition="Scheduler tracing unsupported by this kernel; no tracefs instance was created or modified")
        postflight_report.write_text(json.dumps(record, indent=2) + "\n")
        return record
    root, name = proof["tracefsRoot"], proof["instanceName"]
    path = _instance_path(root, name)
    require(path == proof["instancePath"] and proof.get("instanceCreated") is True,
            "Refusing to inspect an unowned tracefs instance")
    execute = recorder or AdbRecorder(prefix, postflight_report.parent / "ftrace-postflight-commands")

    def read(label, command):
        code, output = execute(label, command)
        require(code == 0, "Private tracefs postflight read failed: " + label)
        return output

    def absent(label, command):
        code, output = execute(label, command, allow_failure=True)
        require(code == 1 and output == "", "A trace client remains active after the foreground scope: " + label)
        return output

    tracing_on = read("postflight-tracing-on", "cat " + path + "/tracing_on")
    current_tracer = read("postflight-current-tracer", "cat " + path + "/current_tracer")
    require(tracing_on == "0" and current_tracer == "nop",
            "The private tracefs instance is still recording or has a non-default tracer")
    raw = execute("postflight-perfetto-service-state", "perfetto --query-raw", binary=True)
    require(raw[0] == 0, "Could not query Perfetto after foreground trace completion")
    state = service_state(raw[1])
    perfetto_clients = absent("postflight-perfetto-clients", "pidof perfetto")
    atrace_clients = absent("postflight-atrace-clients", "pidof atrace")
    events_before = read("postflight-events-enabled-before", "cat " + path + "/events/enable")
    require(state["numSessions"] == state["numSessionsStarted"] == state["listedSessions"] == 0,
            "A Perfetto session is still active after the foreground scope")
    # Perfetto may leave its event bitmap armed after the writer exits. The
    # instance is uniquely owned by this disposable test and has no clients;
    # disabling events here cannot touch the global tracefs instance.
    if events_before != "0":
        code, output = execute("postflight-events-disable",
                               "printf '%s\\n' 0 > " + path + "/events/enable")
        require(code == 0 and output == "", "Could not disable residual events in the private tracefs instance")
    events_after = read("postflight-events-enabled-after", "cat " + path + "/events/enable")
    require(events_after == "0", "Private tracefs event bitmap did not return to zero")
    record.update(passed=True, state={"tracingOn": tracing_on, "currentTracer": current_tracer,
                                      "eventsEnabledBefore": events_before, "eventsEnabledAfter": events_after},
                  serviceState=state, perfettoClientPids=perfetto_clients, atraceClientPids=atrace_clients,
                  commands=getattr(execute, "records", []))
    postflight_report.write_text(json.dumps(record, indent=2) + "\n")
    return record


def validate_postflight(postflight_report, preparation_report):
    require(postflight_report.is_file() and 0 < postflight_report.stat().st_size <= 128 * 1024,
            "Missing or oversized private tracefs postflight proof")
    proof = json.loads(preparation_report.read_text())
    record = json.loads(postflight_report.read_text())
    require(record.get("schemaVersion") == 1 and record.get("passed") is True
            and record.get("applicable") is bool(proof.get("applicable"))
            and record.get("instanceName") == proof.get("instanceName")
            and record.get("instancePath") == proof.get("instancePath")
            and record.get("tracefsSupported", proof.get("tracefsSupported", True)) == proof.get("tracefsSupported", True),
            "Postflight proof does not match the prepared private instance")
    if not proof.get("applicable"):
        require(record.get("commands") == [], "A 4 KiB guest must not run private tracefs postflight commands")
        return {"passed": True, "applicable": False, "disposition": "No private instance"}
    if proof.get("tracefsSupported") is False:
        require(record.get("commands") == [] and record.get("tracefsSupported") is False
                and record.get("instanceName") is None and record.get("instancePath") is None,
                "Unsupported tracing postflight must not claim an instance or perform tracefs operations")
        return {"passed": True, "applicable": True, "supported": False,
                "disposition": "No tracefs instance was created because required scheduler events are absent"}
    path = proof["instancePath"]
    plan = [
        ("postflight-tracing-on", "cat " + path + "/tracing_on", 0),
        ("postflight-current-tracer", "cat " + path + "/current_tracer", 0),
        ("postflight-perfetto-service-state", "perfetto --query-raw", 0),
        ("postflight-perfetto-clients", "pidof perfetto", 1),
        ("postflight-atrace-clients", "pidof atrace", 1),
        ("postflight-events-enabled-before", "cat " + path + "/events/enable", 0),
    ]
    if record["state"]["eventsEnabledBefore"] != "0":
        plan.append(("postflight-events-disable", "printf '%s\\n' 0 > " + path + "/events/enable", 0))
    plan.append(("postflight-events-enabled-after", "cat " + path + "/events/enable", 0))
    observed, prefix = IMAGE.validate_commands(record["commands"], postflight_report.parent / "ftrace-postflight-commands",
                                               plan, binary_names={"postflight-perfetto-service-state"})
    require(observed["postflight-tracing-on"] == "0" and observed["postflight-current-tracer"] == "nop"
            and observed["postflight-events-enabled-before"] == record["state"]["eventsEnabledBefore"]
            and observed["postflight-events-enabled-after"] == "0"
            and ("postflight-events-disable" not in observed or observed["postflight-events-disable"] == "")
            and service_state(observed["postflight-perfetto-service-state"]) == record["serviceState"]
            and record["serviceState"] == {"supportsTracingSessions": True, "numSessions": 0,
                                           "numSessionsStarted": 0, "listedSessions": 0}
            and observed["postflight-perfetto-clients"] == observed["postflight-atrace-clients"] == "",
            "Raw postflight evidence does not prove the private tracefs instance is idle")
    require(record["state"] == {"tracingOn": "0", "currentTracer": "nop",
                             "eventsEnabledBefore": observed["postflight-events-enabled-before"],
                             "eventsEnabledAfter": "0"}
            and record["perfettoClientPids"] == record["atraceClientPids"] == "",
            "Postflight summary contains an active tracing state")
    return {"passed": True, "applicable": True, "instanceName": proof["instanceName"],
            "state": record["state"], "serviceState": record["serviceState"],
            "commandsSha256": hashlib.sha256(json.dumps(record["commands"], sort_keys=True).encode()).hexdigest()}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", default="emulator-5554")
    parser.add_argument("--report", type=Path, default=Path("out/android/ftrace-preparation.json"))
    parser.add_argument("--page-size", type=int, default=16384)
    parser.add_argument("--disposable-emulator", action="store_true")
    options = parser.parse_args()
    prepare(["adb", "-s", options.serial], options.report, options.page_size, options.disposable_emulator)
