#!/usr/bin/env bash
# Host JVM replay of a pinned source snapshot. Requires a JRE and locally provisioned upstream jars.
set -euo pipefail
repo=${1:?first argument must be the repository root}
jars=${2:?second argument must be the toolchain jar directory described in the audit}
self=$(cd -- "$(dirname -- "$0")" && pwd)
repo=$(cd -- "$repo" && pwd)
jars=$(cd -- "$jars" && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$repo"
pkg=android/app/src/main/java/local/waarp/android
testsrc=android/app/src/test/java/local/waarp/android/data
sources=("$pkg/i18n/Localization.kt")
for name in Models RoutingCompiler MobileLiveRouting ConnectionQuality ProfileImporter OpenVpnImporter Hysteria2Ports MasqueImporter ProfileTuning; do sources+=("$pkg/data/$name.kt"); done
suites=(RoutingCompilerTest SystemDnsPolicyTest MobileLiveRoutingTest ConnectionQualityTest ProfileTuningTest ProfileImporterTest Hysteria2PortsTest MasqueImporterTest OpenVpnImporterTest)
for name in "${suites[@]}"; do sources+=("$testsrc/$name.kt"); done
sources+=("$self/RegionAudit.kt")
cp="$jars/json.jar:$jars/junit.jar:$jars/hamcrest-core.jar:$jars/kotlin-stdlib.jar:$jars/android.jar"
java -cp "$jars/*" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -jvm-target 17 -no-stdlib -no-reflect -classpath "$cp" -d "$work/policy.jar" "${sources[@]}"
for name in "${suites[@]}" RegionAudit; do
  echo "$name"
  java -cp "$work/policy.jar:$cp:android/app/src/test/resources" org.junit.runner.JUnitCore "local.waarp.android.data.$name"
done
