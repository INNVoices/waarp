#!/usr/bin/env python3
"""Synthetic host regressions for private tracefs instance preparation."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location("ftrace_prepare", Path(__file__).with_name("android-ftrace-prepare.py"))
PREP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PREP)
IMAGE = PREP.IMAGE
PREFIX = ["adb", "-s", "emulator-5554"]
IDLE_SERVICE = b"\x18\x00\x20\x00\x38\x01"
ACTIVE_SERVICE = b"\x18\x01\x20\x01\x38\x01"
SOURCE_PROPERTIES = """Pkg.Desc=System Image Page Size 16k x86_64 with Google APIs.
Pkg.Revision=4
Pkg.Dependencies=emulator#35.4.9
AndroidVersion.ApiLevel=36.1
AndroidVersion.ExtensionLevel=20
AndroidVersion.IsBaseSdk=true
SystemImage.Abi=x86_64
SystemImage.TagId=google_apis,page_size_16kb
SystemImage.TagDisplay=Google APIs,16 KB Page Size
SystemImage.GpuSupport=true
Addon.VendorId=google
Addon.VendorDisplay=Google Inc.
"""


class FakeRecorder:
    def __init__(self, directory, *, image=False, page=16384, subbuffer=4, uid=0,
                 overrides=None, write_changes=True, directory_name=None):
        self.directory = directory / (directory_name or ("emulator-image-commands" if image else "ftrace-preparation-commands"))
        self.directory.mkdir()
        self.page, self.subbuffer, self.uid = page, subbuffer, uid
        self.instance_subbuffer = 4
        self.overrides, self.write_changes = overrides or {}, write_changes
        self.prefix = PREFIX
        self.records = []

    def __call__(self, name, command, allow_failure=False, binary=False):
        device = dict(IMAGE.EXPECTED_DEVICE, qemu="1", observerUid=self.uid, pageSize=self.page)
        if self.page == 4096:
            device.update(sdk=35, sdkFull="35", kernel="synthetic-fixture-api35")
        defaults = {key.lower(): (0, str(value)) for key, value in device.items()}
        defaults.update({
            "build-type": (0, "userdebug"), "observer-uid": (0, str(self.uid)),
            "page-size-before": (0, str(self.page)), "page-size-after": (0, str(self.page)),
            "tracefs-location-0": (0, ""), "tracefs-location-1": (1, ""),
            "available-sched-switch": (0, "sched/sched_switch"),
            "available-sched-wakeup": (0, "sched/sched_wakeup"),
            "available-sched-wakeup-new": (0, "sched/sched_wakeup_new"),
            "global-subbuffer-before": (0, str(self.subbuffer)), "global-subbuffer-after": (0, str(self.subbuffer)),
            "global-tracing-on": (0, "0"), "global-tracing-on-after": (0, "0"),
            "global-current-tracer": (0, "nop"), "global-current-tracer-after": (0, "nop"),
            "global-events-enabled": (0, "X"), "global-events-enabled-after": (0, "X"),
            "perfetto-service-state": (0, IDLE_SERVICE), "perfetto-clients": (1, ""),
            "atrace-user": (0, ""), "atrace-tags": (0, "0"), "atrace-apps": (0, ""),
            "atrace-clients": (1, ""), "instance-create": (0, ""),
            "instance-subbuffer-before": (0, str(self.instance_subbuffer)),
            "instance-subbuffer-after": (0, str(self.instance_subbuffer)),
            "instance-tracing-on": (0, "0"), "instance-current-tracer": (0, "nop"),
            "instance-events-enabled": (0, "0"), "instance-events-disable": (0, ""),
            "instance-events-disabled": (0, "0"), "instance-subbuffer-write": (0, ""),
            "postflight-tracing-on": (0, "0"), "postflight-current-tracer": (0, "nop"),
            "postflight-events-enabled-before": (0, "0"), "postflight-events-enabled-after": (0, "0"),
            "postflight-events-disable": (0, ""), "postflight-perfetto-service-state": (0, IDLE_SERVICE),
            "postflight-perfetto-clients": (1, ""), "postflight-atrace-clients": (1, ""),
        })
        code, output = self.overrides.get(name, defaults[name])
        if name == "instance-subbuffer-write" and code == 0 and self.write_changes:
            self.instance_subbuffer = 16
        if name == "instance-subbuffer-after" and name not in self.overrides:
            output = str(self.instance_subbuffer)
        row = {"name": name, "arguments": self.prefix + ["shell", command],
               "timeoutSeconds": PREP.COMMAND_TIMEOUT_SECONDS, "perStreamLimitBytes": PREP.OUTPUT_LIMIT,
               "exitCode": code, "timedOut": False, "elapsedSeconds": 0.001,
               "startedOffsetNs": len(self.records) * 2_000_000,
               "finishedOffsetNs": len(self.records) * 2_000_000 + 1_000_000}
        for key, value in (("stdout", output), ("stderr", b"")):
            path = self.directory / f"{len(self.records):02d}-{name}.{key}"
            data = value if isinstance(value, bytes) else str(value).encode()
            path.write_bytes(data)
            row[key] = {"file": path.name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        self.records.append(row)
        return code, output if binary or not isinstance(output, bytes) else output.decode()


class PreparationChecks(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.report = self.directory / "ftrace-preparation.json"
        self.image_report = self.directory / "emulator-image.json"
        self.postflight = self.directory / "ftrace-postflight.json"
        self.sdk = self.directory / "sdk"
        self.properties = self.sdk / IMAGE.IMAGE_RELATIVE
        self.properties.parent.mkdir(parents=True)
        self.properties.write_text(SOURCE_PROPERTIES)

    def tearDown(self):
        self.temporary.cleanup()

    def image(self, page=16384, **arguments):
        recorder = FakeRecorder(self.directory, image=True, page=page, **arguments)
        IMAGE.capture(PREFIX, self.image_report, page, True, sdk_root=self.sdk, recorder=recorder)
        return recorder

    def prepare(self, recorder, expected=16384, disposable=True):
        if not self.image_report.exists():
            self.image(page=expected)
        return PREP.prepare(PREFIX, self.report, expected, disposable, recorder)

    def successful(self, page=16384, **arguments):
        recorder = FakeRecorder(self.directory, page=page, **arguments)
        self.prepare(recorder, expected=page)
        return recorder, json.loads(self.report.read_text())

    def test_four_kib_guest_never_creates_or_touches_tracefs(self):
        recorder, _ = self.successful(page=4096)
        proof = PREP.validate_report(self.report, 4096)
        self.assertFalse(proof["applicable"])
        self.assertFalse(proof["mutated"])
        self.assertFalse(any("tracing" in row["arguments"][-1] or "mkdir " in row["arguments"][-1]
                             for row in recorder.records))

    def test_private_instance_is_resized_without_mutating_global_tracefs(self):
        recorder, proof = self.successful()
        checked = PREP.validate_report(self.report, 16384)
        self.assertTrue(checked["passed"])
        self.assertEqual((4, 16, True), (proof["instanceSubBufferBeforeKb"], proof["instanceSubBufferAfterKb"], proof["mutated"]))
        self.assertEqual(proof["globalBefore"], proof["globalAfter"])
        self.assertEqual("X", proof["globalBefore"]["eventsEnabled"])
        self.assertFalse(proof["globalMutated"])
        self.assertTrue(proof["instanceName"].startswith("waarp_ci_"))
        writes = [row for row in recorder.records if ">" in row["arguments"][-1]]
        self.assertEqual(1, len(writes))
        self.assertIn("/instances/" + proof["instanceName"] + "/buffer_subbuf_size_kb", writes[0]["arguments"][-1])
        self.assertFalse(any(row["arguments"][-1] == "printf '%s\\n' 16 > /sys/kernel/tracing/buffer_subbuf_size_kb"
                             for row in recorder.records))

    def test_global_bpf_event_is_observed_but_never_disabled_or_rejected(self):
        recorder, proof = self.successful(overrides={"global-events-enabled": (0, "X")})
        self.assertEqual("X", proof["globalBefore"]["eventsEnabled"])
        self.assertEqual("X", proof["globalAfter"]["eventsEnabled"])
        self.assertEqual("0", proof["instanceBefore"]["eventsEnabled"])
        self.assertTrue(PREP.validate_report(self.report, 16384)["passed"])
        self.assertFalse(any(">" in row["arguments"][-1] and "/sys/kernel/tracing/" in row["arguments"][-1]
                             and "/instances/" not in row["arguments"][-1] for row in recorder.records))

    def test_already_correct_private_geometry_is_not_written(self):
        recorder = FakeRecorder(self.directory)
        recorder.instance_subbuffer = 16
        recorder.overrides["instance-subbuffer-before"] = (0, "16")
        recorder.overrides["instance-subbuffer-after"] = (0, "16")
        self.prepare(recorder)
        proof = json.loads(self.report.read_text())
        self.assertFalse(proof["mutated"])
        self.assertNotIn("instance-subbuffer-write", [row["name"] for row in recorder.records])
        self.assertTrue(PREP.validate_report(self.report, 16384)["passed"])

    def test_missing_required_scheduler_event_is_refused_before_instance_creation(self):
        recorder = FakeRecorder(self.directory, overrides={"available-sched-wakeup-new": (1, "")})
        with self.assertRaisesRegex(ValueError, "Required scheduler ftrace event is unavailable"):
            self.prepare(recorder)
        proof = json.loads(self.report.read_text())
        self.assertFalse(proof["instanceCreated"])
        self.assertFalse(proof["globalMutated"])

    def test_missing_scheduler_events_can_skip_only_performance_tracing_without_mutation(self):
        self.image()
        recorder = FakeRecorder(self.directory, overrides={"available-sched-switch": (1, "")})
        proof = PREP.prepare(PREFIX, self.report, 16384, True, recorder, allow_missing_events=True)
        self.assertTrue(proof["passed"])
        self.assertFalse(proof["tracefsSupported"])
        self.assertEqual(["sched/sched_switch"], proof["unsupportedEvents"])
        self.assertFalse(proof["instanceCreated"])
        self.assertFalse(proof["mutationAttempted"])
        checked = PREP.validate_report(self.report, 16384)
        self.assertTrue(checked["passed"])
        self.assertFalse(checked["supported"])
        self.assertIsNone(checked["instanceName"])
        self.assertFalse(any("mkdir " in row["arguments"][-1] or " > " in row["arguments"][-1]
                             for row in recorder.records))
        postflight = PREP.verify_instance_idle(PREFIX, self.report, self.postflight)
        self.assertTrue(postflight["passed"])
        self.assertFalse(PREP.validate_postflight(self.postflight, self.report)["supported"])

    def test_active_global_perfetto_session_is_refused_before_instance_creation(self):
        recorder = FakeRecorder(self.directory, overrides={"perfetto-service-state": (0, ACTIVE_SERVICE)})
        with self.assertRaisesRegex(ValueError, "session is active or armed"):
            self.prepare(recorder)
        proof = json.loads(self.report.read_text())
        self.assertFalse(proof["instanceCreated"])
        self.assertFalse(proof["globalMutated"])

    def test_active_global_tracer_is_refused(self):
        recorder = FakeRecorder(self.directory, overrides={"global-current-tracer": (0, "function")})
        with self.assertRaisesRegex(ValueError, "global tracefs instance has an active tracer"):
            self.prepare(recorder)
        self.assertFalse(json.loads(self.report.read_text())["instanceCreated"])

    def test_legacy_atrace_client_is_refused(self):
        recorder = FakeRecorder(self.directory, overrides={"atrace-clients": (0, "444")})
        with self.assertRaisesRegex(ValueError, "legacy atrace client"):
            self.prepare(recorder)
        self.assertFalse(json.loads(self.report.read_text())["instanceCreated"])

    def test_private_instance_inherited_events_are_cleared_before_resize(self):
        recorder = FakeRecorder(self.directory, overrides={"instance-events-enabled": (0, "X")})
        self.prepare(recorder)
        proof = json.loads(self.report.read_text())
        self.assertTrue(proof["instanceCreated"])
        self.assertTrue(proof["instanceEventsMutationAttempted"])
        self.assertTrue(proof["instanceEventsMutated"])
        self.assertTrue(proof["mutated"])
        self.assertEqual("0", proof["instanceEventsAfterDisable"])
        self.assertTrue(PREP.validate_report(self.report, 16384)["passed"])
        self.assertFalse(proof["globalMutated"])

    def test_unknown_private_instance_event_state_is_refused(self):
        recorder = FakeRecorder(self.directory, overrides={"instance-events-enabled": (0, "unexpected")})
        with self.assertRaisesRegex(ValueError, "recording or has an unknown event state"):
            self.prepare(recorder)
        self.assertFalse(json.loads(self.report.read_text())["mutated"])

    def test_private_instance_tracer_must_be_nop(self):
        recorder = FakeRecorder(self.directory, overrides={"instance-current-tracer": (0, "function")})
        with self.assertRaisesRegex(ValueError, "private tracefs instance is not empty and idle"):
            self.prepare(recorder)
        self.assertFalse(json.loads(self.report.read_text())["mutated"])

    def test_private_instance_recording_must_be_off(self):
        recorder = FakeRecorder(self.directory, overrides={"instance-tracing-on": (0, "1")})
        with self.assertRaisesRegex(ValueError, "private tracefs instance is not empty and idle"):
            self.prepare(recorder)
        self.assertFalse(json.loads(self.report.read_text())["mutated"])

    def test_physical_device_is_refused_before_instance_creation(self):
        recorder = FakeRecorder(self.directory, overrides={"qemu": (0, "0")})
        with self.assertRaisesRegex(ValueError, "physical"):
            self.prepare(recorder)
        self.assertFalse(json.loads(self.report.read_text())["instanceCreated"])

    def test_explicit_ownership_is_required(self):
        recorder = FakeRecorder(self.directory)
        with self.assertRaisesRegex(ValueError, "ownership"):
            self.prepare(recorder, disposable=False)
        self.assertEqual([], recorder.records)

    def test_mismatched_guest_page_is_not_repaired(self):
        recorder = FakeRecorder(self.directory, page=4096)
        with self.assertRaisesRegex(ValueError, "unchanged test matrix"):
            self.prepare(recorder)
        self.assertFalse(json.loads(self.report.read_text())["mutationAttempted"])

    def test_missing_tracefs_control_has_no_fallback_mutation(self):
        recorder = FakeRecorder(self.directory, overrides={"tracefs-location-0": (1, ""), "tracefs-location-1": (1, "")})
        with self.assertRaisesRegex(ValueError, "no supported tracefs geometry"):
            self.prepare(recorder)
        self.assertFalse(json.loads(self.report.read_text())["mutationAttempted"])

    def test_second_allowlisted_tracefs_root_is_bound_exactly(self):
        recorder = FakeRecorder(self.directory, overrides={"tracefs-location-0": (1, ""), "tracefs-location-1": (0, "")})
        self.prepare(recorder)
        self.assertEqual("/sys/kernel/debug/tracing", json.loads(self.report.read_text())["tracefsRoot"])
        self.assertTrue(PREP.validate_report(self.report, 16384)["passed"])

    def test_unsupported_private_geometry_is_not_guessed(self):
        recorder = FakeRecorder(self.directory, overrides={"instance-subbuffer-before": (0, "8")})
        with self.assertRaisesRegex(ValueError, "Unexpected private-instance geometry"):
            self.prepare(recorder)
        self.assertFalse(json.loads(self.report.read_text())["mutated"])

    def test_global_state_change_is_rejected(self):
        recorder = FakeRecorder(self.directory, overrides={"global-events-enabled-after": (0, "0")})
        with self.assertRaisesRegex(ValueError, "Global tracefs geometry or recording state changed"):
            self.prepare(recorder)
        self.assertFalse(json.loads(self.report.read_text())["globalMutated"])

    def test_proof_rejects_tampered_instance_name(self):
        _, proof = self.successful()
        proof["instanceName"] = "foreign"
        proof["instancePath"] = proof["tracefsRoot"] + "/instances/foreign"
        self.report.write_text(json.dumps(proof))
        with self.assertRaisesRegex(ValueError, "Unallowlisted tracefs instance identity"):
            PREP.validate_report(self.report, 16384)

    def test_proof_rejects_global_mutation_claim(self):
        _, proof = self.successful()
        proof["globalMutated"] = True
        self.report.write_text(json.dumps(proof))
        with self.assertRaisesRegex(ValueError, "out-of-scope trace preparation"):
            PREP.validate_report(self.report, 16384)

    def test_proof_rejects_raw_global_readback_tampering(self):
        recorder, proof = self.successful()
        row = next(row for row in proof["commands"] if row["name"] == "global-events-enabled-after")
        path = recorder.directory / row["stdout"]["file"]
        path.write_text("0")
        row["stdout"].update(bytes=1, sha256=hashlib.sha256(b"0").hexdigest())
        self.report.write_text(json.dumps(proof))
        with self.assertRaisesRegex(ValueError, "Raw private-instance or global non-mutation observations disagree"):
            PREP.validate_report(self.report, 16384)

    def test_proof_rejects_raw_instance_readback_tampering(self):
        recorder, proof = self.successful()
        row = next(row for row in proof["commands"] if row["name"] == "instance-subbuffer-after")
        path = recorder.directory / row["stdout"]["file"]
        path.write_text("4")
        row["stdout"].update(bytes=1, sha256=hashlib.sha256(b"4").hexdigest())
        self.report.write_text(json.dumps(proof))
        with self.assertRaisesRegex(ValueError, "Raw private-instance or global non-mutation observations disagree"):
            PREP.validate_report(self.report, 16384)

    def test_postflight_requires_idle_private_instance_and_no_perfetto_clients(self):
        self.successful()
        recorder = FakeRecorder(self.directory, directory_name="ftrace-postflight-commands")
        proof = PREP.verify_instance_idle(PREFIX, self.report, self.postflight, recorder)
        self.assertTrue(proof["passed"])
        self.assertTrue(PREP.validate_postflight(self.postflight, self.report)["passed"])

    def test_postflight_clears_residual_events_only_in_private_instance(self):
        self.successful()
        recorder = FakeRecorder(self.directory, directory_name="ftrace-postflight-commands",
                                overrides={"postflight-events-enabled-before": (0, "X")})
        result = PREP.verify_instance_idle(PREFIX, self.report, self.postflight, recorder)
        self.assertTrue(result["passed"])
        self.assertEqual("X", result["state"]["eventsEnabledBefore"])
        self.assertEqual("0", result["state"]["eventsEnabledAfter"])
        self.assertIn("postflight-events-disable", [row["name"] for row in recorder.records])
        self.assertTrue(PREP.validate_postflight(self.postflight, self.report)["passed"])

    def test_postflight_rejects_active_recording(self):
        self.successful()
        recorder = FakeRecorder(self.directory, directory_name="ftrace-postflight-commands",
                                overrides={"postflight-tracing-on": (0, "1")})
        with self.assertRaisesRegex(ValueError, "still recording"):
            PREP.verify_instance_idle(PREFIX, self.report, self.postflight, recorder)

    def test_postflight_rejects_active_perfetto_session(self):
        self.successful()
        recorder = FakeRecorder(self.directory, directory_name="ftrace-postflight-commands",
                                overrides={"postflight-perfetto-service-state": (0, ACTIVE_SERVICE)})
        with self.assertRaisesRegex(ValueError, "session is active or armed"):
            PREP.verify_instance_idle(PREFIX, self.report, self.postflight, recorder)

    def test_unverifiable_perfetto_service_state_is_not_assumed_idle(self):
        for raw in (b"", b"\x18\x00\x20\x00", b"\x38\x01\x38\x01", b"\x38\x01\x32\x00",
                    b"\x38\x01\x18\x01", b"\x38\x01\x20\x01", b"\x38\x80"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                PREP.service_state(raw)

    def test_runtime_image_revision_and_fingerprint_remain_pinned(self):
        self.properties.write_text(SOURCE_PROPERTIES.replace("Pkg.Revision=4", "Pkg.Revision=5"))
        with self.assertRaisesRegex(ValueError, "package/revision"):
            self.image()
        self.assertTrue((self.directory / "emulator-image-source.properties").is_file())

    def test_native_image_observer_uid_2000_needs_no_root_or_tracefs(self):
        self.image(uid=2000)
        proof = IMAGE.validate_report(self.image_report, 16384)
        self.assertEqual(2000, proof["device"]["observerUid"])
        self.assertFalse(proof["deviceModified"])

    def test_actual_recorder_keeps_binary_query_bytes_and_return_code(self):
        from unittest.mock import patch
        recorder = IMAGE.AdbRecorder(PREFIX, self.directory / "actual-recorder")
        def fake_run(arguments, **options):
            options["stdout"].write(IDLE_SERVICE)
            return type("Result", (), {"returncode": 0})()
        with patch.object(IMAGE.subprocess, "run", side_effect=fake_run):
            code, raw = recorder("service", "perfetto --query-raw", binary=True)
        self.assertEqual((0, IDLE_SERVICE), (code, raw))


if __name__ == "__main__":
    unittest.main()
