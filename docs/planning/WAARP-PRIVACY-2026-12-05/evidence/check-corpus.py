#!/usr/bin/env python3
"""Verify the December 2026 corpus offline using Python 3 standard library."""
import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


def require(ok, context):
    if not ok:
        raise ValueError(context)


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_json(path):
    return json.loads(path.read_bytes())


def unique_by(rows, key):
    result = {r[key]: r for r in rows}
    require(len(result) == len(rows), f"Duplicate {key}")
    return result


def url(text):
    parts = urlsplit(text)
    require(parts.scheme == "https" and parts.hostname, f"Missing HTTPS source: {text!r}")
    return parts


def groups(rows, countries):
    result = defaultdict(list)
    for row in rows:
        require(row["iso2"] in countries, f"Unknown case/service country: {row['iso2']}")
        url(row["source"])
        result[row["iso2"]].append(row)
    return result


FROZEN_DIGEST = {
    "ooni-agg.json": "238179a2dd5a0d6ec09dc8ea1c91548dbc0f3d1fcd340c674d3e7253dfd222c3",
    "ooni-year.json": "85c9f7ed4e282c5ebf3646f3fa929c7cb8a6d1455a10fd25ba8f86778a0bf7ff",
}
MONTH = {
    "OONI_ноябрь_2026_всего": "measurement_count",
    "OONI_помечены_confirmed": "confirmed_count",
    "OONI_помечены_anomaly": "anomaly_count",
    "OONI_технические_ошибки": "failure_count",
    "OONI_помечены_ok": "ok_count",
}
YEAR = {
    "OONI_год_до_01.12.2026_измерения": "measurement_count",
    "OONI_год_помечены_confirmed": "confirmed_count",
}


def measurements(root, manifest, name, since, columns, countries):
    path = root / "snapshots" / name
    fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
    require(fingerprint == manifest["sha256"][name] == FROZEN_DIGEST[name], f"{name}: snapshot digest differs")
    source = manifest["sources"][name]
    parts = url(source)
    query = dict(test_name=["web_connectivity"], category_code=["ANON"], axis_x=["probe_cc"],
                 since=[since], until=["2026-12-01"])
    require(parts.hostname == "api.ooni.io" and parts.path == "/api/v1/aggregation"
            and parse_qs(parts.query) == query, f"{name}: unexpected source or period")
    indexed = unique_by(read_json(path)["result"], "probe_cc")
    require(indexed.keys() <= countries.keys(), f"{name}: unknown country")
    for cc, row in indexed.items():
        for key in MONTH.values():
            require(type(row[key]) is int and row[key] >= 0, f"{name}/{cc}: invalid count {key}")
        total = sum(row[k] for k in ("confirmed_count", "failure_count", "ok_count", "anomaly_count"))
        require(row["measurement_count"] == total, f"{name}/{cc}: inconsistent sum")
    for cc, row in countries.items():
        for field, key in columns.items():
            expected = str(indexed[cc][key]) if cc in indexed else ""
            require(row[field] == expected, f"{name}/{cc}: {field} differs (blank is distinct from zero)")
        if name == "ooni-agg.json":
            probe = url(row["ссылка_агрегат_по_стране"])
            require(probe.hostname == parts.hostname and probe.path == parts.path
                    and parse_qs(probe.query) == dict(query, probe_cc=[cc]), f"{cc}: country query differs")
    return indexed


def check(root):
    data = root / "data"
    countries = unique_by(csv_rows(data / "countries.csv"), "код")
    cases = csv_rows(data / "cases.csv")
    services = csv_rows(data / "services.csv")
    ru = unique_by(csv_rows(data / "ru-apps.csv"), "приложение")
    by_case, by_service = groups(cases, countries), groups(services, countries)
    manifest = read_json(root / "snapshots" / "snapshot.json")
    require(manifest["date"] == "2026-12-05", "Unexpected extraction date")
    month = measurements(root, manifest, "ooni-agg.json", "2026-11-01", MONTH, countries)
    year = measurements(root, manifest, "ooni-year.json", "2025-12-01", YEAR, countries)
    for cc, row in countries.items():
        entries, extras = by_case.get(cc, []), by_service.get(cc, [])
        require(cc.isascii() and cc.isalpha() and cc.isupper() and len(cc) == 2
                and row["страна_или_территория"].strip(), f"Invalid region {cc!r}")
        basis = "дополнительный код" if cc == "XK" else "ISO 3166-1"
        require(row["тип_кода"] == basis, f"{cc}: code type")
        mechanisms = " | ".join(r["kind"] for r in entries) or "нет отдельного кейса в этой версии"
        require(row["разобранные_механизмы"] == mechanisms, f"{cc}: case descriptions")
        names = " | ".join(r["service"] for r in extras)
        require(row["дополнительные_сервисы_с_публичным_правилом"] == names, f"{cc}: service names")
        require(row["источники_кейсов"] == " | ".join(r["source"] for r in entries + extras),
                f"{cc}: source links")
        # Only explicitly sourced case statements can populate the government-transfer field.
        states = " | ".join(dict.fromkeys(r["vpn_to_state"] for r in entries)) or "не установлено в корпусе"
        require(row["передача_властям_сведений_именно_о_VPN"] == states, f"{cc}: state attribution")
    for name, row in ru.items():
        require(row["дата_повторного_отчета"] == "2026-04-16" and row["ос"] == "Android",
                f"{name}: report date/platform")
        require(row["передача_госоргану"] == "Передача госоргану по этому APK в исследовании не установлена",
                f"{name}: attribution differs from April snapshot")
        for k, v in row.items():
            if k.startswith("ссылка_"):
                cite = url(v)
                require(cite.hostname == "rks.global" and cite.path.endswith("/russian_apps_search_for_vpn_ru.pdf")
                        and cite.fragment.startswith("page="), f"{name}: source or page reference")
    require(all(s["evidence_limit"].strip() for s in services), "Missing service evidence boundary")
    direct = set(by_case) | set(by_service)
    apple = {c for c, r in countries.items() if r["источник_Apple_страна"]}
    fh = {c for c, r in countries.items() if r["книга_FH"]}
    for c in apple:
        require(url(countries[c]["источник_Apple_страна"]).hostname in ("www.apple.com", "apple.com"),
                f"{c}: Apple source")
    for c in fh:
        require(countries[c]["книга_FH"] == manifest["sources"]["fh-data"], f"{c}: FH source")
    amounts = tuple(sum(int(countries[c][field]) for c in apple) for field in
                    ("Apple_H2_2025_запросы_об_аккаунтах", "Apple_только_метаданные", "Apple_предоставлен_контент"))
    require(amounts == (32240, 16992, 10117), "Apple reported totals")
    studies = direct | apple | fh
    known = studies | month.keys() | year.keys()
    observed = {
        "rows": len(countries),
        "iso": len(countries) - int("XK" in countries),
        "fh_reviewed": len(fh),
        "fh_positive": sum(countries[c]["FH_блокировка_инструментов_2020_март2025"] ==
                           "да, зарегистрировано" for c in fh),
        "apple": len(apple),
        "cases": len(cases),
        "services": len(services),
        "countries_cases_or_services": len(direct),
        "countries_any_study_data": len(studies),
        "ooni_jurisdictions": len(month),
        "ooni_measurements": sum(r["measurement_count"] for r in month.values()),
        "ooni_confirmed": sum(r["confirmed_count"] for r in month.values()),
        "any_source": len(known),
        "country_only_placeholders": len(countries) - len(known),
        "ooni_year_jurisdictions": len(year),
    }
    require(observed == read_json(root / "snapshots" / "stats.json"), "Coverage totals differ from stats.json")
    require(len(ru) == 30 and len(countries) == 250 and "XK" in countries, "Release snapshot sizes")
    return {**observed, "ru_apks": len(ru), "ooni_country_cells": len(countries)*(len(MONTH)+len(YEAR)),
            "snapshot_digests_checked": 2}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path(__file__).resolve().parents[1] / "corpus")
    args = parser.parse_args()
    print(json.dumps(check(args.corpus), indent=2))
