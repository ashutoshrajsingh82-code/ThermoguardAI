"""Deterministic Copilot retrieval over audited local evidence.

No external LLM is used. Measured observations, benchmark evaluation and
synthetic what-if results are kept in separate response modes and provenance.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

try:
    from app.modules.data_integration.service import build_capabilities, build_catalog, read_canonical_series
except ModuleNotFoundError:
    from backend.app.modules.data_integration.service import build_capabilities, build_catalog, read_canonical_series

ROOT = Path(__file__).resolve().parents[4]
MAPPING_PATH = ROOT / "datasets" / "mappings" / "canonical_real_fields.json"


def _json(relative: str) -> Any:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def _result(answer: str, *, sources: list[str] | None = None, provenance: str | None = None,
            limitations: list[str] | None = None, evidence: list[dict[str, Any]] | None = None,
            missing_fields: list[str] | None = None, ingestion_action: str | None = None,
            mode: str = "AUDIT_RETRIEVAL", numerical_analysis: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"answer": answer, "sources": sources or [], "provenance_label": provenance,
            "limitations": limitations or [], "evidence": evidence or [],
            "missing_fields": missing_fields or [], "ingestion_action": ingestion_action,
            "mode": mode, "numerical_analysis": numerical_analysis}


def _plant_gap(*, demand: bool = False, recovery: bool = False) -> dict[str, Any]:
    if demand:
        missing = ["plant thermal/steam demand target", "target engineering unit", "plant/equipment identity and system boundary",
                   "source timestamp, timezone and verified cadence", "sensor quality flags and source provenance"]
        action = ("Register the historian export in the dataset staging audit, then provide authoritative tag-to-meaning and unit documentation, "
                  "equipment identity, timestamp/timezone/cadence and quality metadata. Review and promote the mapping before demand retrieval or forecasting.")
        text = ("Plant thermal demand is unavailable: the audited catalogue has no verified plant-demand target. Boiler output and electricity consumption "
                "are not substituted for plant demand. Missing fields: " + "; ".join(missing) + ".")
    elif recovery:
        missing = ["identified measured waste-heat source and thermal-load boundaries", "source/load equipment identity and common plant identity",
                   "verified source and load temperatures and units", "source flow plus specific heat capacity or measured thermal power",
                   "load demand power and required supply temperature", "exchanger effectiveness and minimum approach", "aligned schedules/timestamps and quality flags"]
        action = ("Register source and load historian records through the staging audit with authoritative semantic/unit mappings and equipment IDs; "
                  "add independently sourced exchanger constraints and aligned timestamps, review/promote, then rerun the measured ThermoSync audit.")
        text = "Measured plant heat recovery cannot be assessed. Missing fields: " + "; ".join(missing) + "."
    else:
        missing = ["the requested measured field or target", "documented meaning and unit", "equipment identity where an equipment claim is requested",
                   "timestamp/cadence and quality metadata", "source provenance"]
        action = ("Register the source file using the dataset staging audit, attach authoritative field/unit and equipment documentation, "
                  "then review and promote the mapping to the active registry.")
        text = "The requested plant fact is not present in verified measured evidence. Missing fields: " + "; ".join(missing) + "."
    return _result(text, sources=["datasets/audits/dataset_inventory.json", "datasets/mappings/canonical_real_fields.json"],
                   limitations=["No plant fact is inferred from benchmark or synthetic records."], missing_fields=missing,
                   ingestion_action=action, mode="INSUFFICIENT_REAL_DATA")


def _requested_series(question: str) -> tuple[str, str] | None:
    if not MAPPING_PATH.is_file():
        return None
    mapping = json.loads(MAPPING_PATH.read_text(encoding="utf-8")).get("datasets", {})
    text = question.lower()
    normalized_text = re.sub(r"[^a-z0-9]", "", text)
    text_tokens = set(re.findall(r"[a-z0-9]+", text))
    scored = []
    for dataset_id, spec in mapping.items():
        for field in spec.get("fields", []):
            aliases = [dataset_id, field.get("canonical_field", ""), field.get("source_column", ""), field.get("meaning", "")]
            tokens = set(re.findall(r"[a-z0-9]+", " ".join(aliases)))
            tokens.difference_update({"from", "dataset", "description", "source", "feature", "label", "and", "the", "of"})
            normalized_aliases = [re.sub(r"[^a-z0-9]", "", alias.lower()) for alias in aliases if alias]
            score = max((len(alias) for alias in normalized_aliases if len(alias) > 4 and alias in normalized_text), default=0)
            score += len(tokens & text_tokens)
            if score:
                scored.append((score, dataset_id, field["canonical_field"]))
    if not scored:
        return None
    best = max(row[0] for row in scored)
    matches = [(dataset_id, field) for score, dataset_id, field in scored if score == best]
    return matches[0] if len(matches) == 1 else None


def _series_answer(dataset_id: str, field_name: str) -> dict[str, Any]:
    try:
        series = read_canonical_series(dataset_id, field_name, offset=None, limit=1)
    except (FileNotFoundError, KeyError, ValueError) as exc:
        return _result(f"The requested measured series {dataset_id}/{field_name} is unavailable: {exc}",
                       sources=["datasets/mappings/canonical_real_fields.json"], limitations=["No synthetic fallback was used."],
                       missing_fields=[f"available audited series {dataset_id}/{field_name}"],
                       ingestion_action="Check the active dataset registry, source checksum and reviewed canonical field mapping.",
                       mode="INSUFFICIENT_REAL_DATA")
    row = series["records"][-1] if series.get("records") else None
    if row is None or row.get("value") is None:
        return _result(f"No finite latest source reading is available for {dataset_id}/{field_name}.",
                       sources=[series["source_path"], "datasets/mappings/canonical_real_fields.json"],
                       provenance=series.get("provenance_label"), limitations=series.get("limitations", []),
                       evidence=[{"dataset_id": dataset_id, "field": field_name, "unit": series.get("source_unit"),
                                  "time_range": None, "provenance": series.get("provenance_label"),
                                  "source": series.get("source_path"), "source_sha256": series.get("source_sha256")}],
                       missing_fields=[field_name + " latest finite observation"],
                       ingestion_action="Ingest or restore source rows with finite values, preserving the original timestamp and quality flags.",
                       mode="MEASURED_SERIES_RETRIEVAL")
    source_unit = series.get("source_unit") or "unit unresolved"
    timestamp = row.get("timestamp")
    answer = (f"Latest stored {series.get('meaning', field_name)} for {dataset_id}/{field_name}: {row['value']} {source_unit} at {timestamp} "
              f"(source cadence {series.get('sampling_interval_seconds')} seconds; timezone {series.get('timezone') or 'unspecified'}). "
              "This is a historical source observation, not a live reading from the plant or a plant-demand estimate.")
    if series.get("unit_status") not in {"verified", "source_documented"}:
        answer += " The source unit notation is retained, but its unit basis is unresolved."
    return _result(answer, sources=[series["source_path"], "datasets/mappings/canonical_real_fields.json"],
                   provenance=series.get("provenance_label"), limitations=series.get("limitations", []),
                   evidence=[{"dataset_id": dataset_id, "field": field_name, "source_tag": series.get("source_column"),
                              "unit": source_unit, "unit_status": series.get("unit_status"), "time_range": [timestamp, timestamp],
                              "provenance": series.get("provenance_label"), "source": series.get("source_path"),
                              "source_sha256": series.get("source_sha256")}], mode="MEASURED_SERIES_RETRIEVAL")


def _catalog_answer() -> dict[str, Any]:
    catalog = build_catalog()
    rows = catalog.get("datasets", [])
    evidence = [{"dataset_id": row["dataset_id"], "origin": row.get("origin"), "files_present": row.get("present_file_count", 0),
                 "verified_fields": [field.get("canonical_field") for field in row.get("verified_fields", [])],
                 "source_files": [{"path": file.get("path"), "sha256": file.get("sha256")} for file in row.get("files", [])],
                 "audit_time": row.get("audit_timestamp_utc"), "unit": "file count and verified-field count",
                 "time_range": f"audit snapshot at {row.get('audit_timestamp_utc')}; not an observation range"} for row in rows]
    summary = "; ".join(f"{row['dataset_id']} [{row.get('origin', 'UNKNOWN')}], {row.get('present_file_count', 0)} files, "
                        f"{len(row.get('verified_fields', []))} verified mapped fields" for row in rows)
    return _result(f"Current audited local catalogue: {summary}. Staged registrations remain review-only.",
                   sources=["datasets/audits/dataset_inventory.json", "datasets/audits/{dataset_id}.json",
                            "datasets/mappings/canonical_real_fields.json"], provenance="MIXED_SOURCE_PROVENANCE",
                   limitations=catalog.get("limitations", []), evidence=evidence, mode="AUDITED_CATALOGUE_RETRIEVAL")


def _model_answer() -> dict[str, Any]:
    report_path = "data/processed/phase14/model_readiness_and_results.json"
    report = _json(report_path)
    experiments = report.get("experiments", {})
    parts, evidence = [], []
    for model_id in ("openml_steam_output_flow_1step", "uci_electricity_usage_1step"):
        metadata_path = f"data/processed/phase14/{model_id}/metadata.json"
        evaluation_path = f"data/processed/phase14/{model_id}/evaluation.json"
        metadata, evaluation = _json(metadata_path), _json(evaluation_path)
        test = evaluation.get("metrics_by_partition", {}).get("test", {}).get("random_forest", {})
        time_range = evaluation.get("metrics_by_partition", {}).get("test", {})
        start, end = time_range.get("target_start_timestamp"), time_range.get("target_end_timestamp")
        unit = metadata.get("target_unit", "unit unavailable")
        provenance = metadata.get("provenance_label", "UNKNOWN")
        parts.append(f"{model_id} ({metadata.get('dataset_id')}): target {metadata.get('target_meaning', metadata.get('target_field'))}; "
                     f"test MAE {test.get('mae', 'unavailable')} {unit}, RMSE {test.get('rmse', 'unavailable')} {unit}, "
                     f"R-squared {test.get('r_squared', 'unavailable')} (unitless). Test target time range {start} through {end}; "
                     f"provenance {provenance}. This is a one-step source-series model, not plant thermal-demand forecasting.")
        evidence.append({"model_id": model_id, "dataset_id": metadata.get("dataset_id"), "target": metadata.get("target_field"),
                         "unit": unit, "unit_status": metadata.get("unit_status"), "metrics": {"mae": test.get("mae"),
                         "rmse": test.get("rmse"), "r_squared": test.get("r_squared"), "n": test.get("n")},
                         "time_range": [start, end], "evaluation_split": "chronological test", "provenance": provenance,
                         "source": metadata.get("source_file"), "source_sha256": metadata.get("source_sha256"),
                         "evaluation_report": evaluation_path, "metadata_report": metadata_path})
    return _result(" ".join(parts) + " Neither model forecasts plant thermal demand.", sources=[report_path, "data/processed/phase14/openml_steam_output_flow_1step/evaluation.json",
                                               "data/processed/phase14/uci_electricity_usage_1step/evaluation.json"],
                   provenance="REAL_MEASURED", limitations=["Evaluation is historical and source-specific; it does not establish plant demand capability."],
                   evidence=evidence, mode="MODEL_EVALUATION_RETRIEVAL")


def answer(question: str, what_if: dict | None = None) -> dict:
    text = question.strip().lower()
    if what_if is not None:
        fields = ["verified measured heat-source records and capacities", "verified thermal-load demand and units",
                  "engineering constraints and aligned operating timestamps"]
        return _result("I cannot calculate an operational what-if because verified measured source/load inputs are unavailable.",
                       limitations=["Synthetic optimisation is disabled in the operational Copilot."], missing_fields=fields,
                       ingestion_action="Register audited measured source/load records and verified engineering constraints before requesting a what-if calculation.",
                       mode="INSUFFICIENT_REAL_DATA")

    plant_terms = ("my plant", "our plant", "plant demand", "plant thermal demand", "current plant", "live plant",
                   "actual site", "my boiler", "our boiler", "our site", "our source", "our load", "our heat",
                   "our system", "real plant recovery", "plant savings", "actual recovery", "measured recovery")
    if any(term in text for term in plant_terms):
        return _plant_gap(demand=any(term in text for term in ("demand", "load")),
                          recovery=any(term in text for term in ("heat", "recovery", "source", "load")))

    if any(term in text for term in ("actual fault", "confirmed fault", "real steam leak", "real steam trap", "our sensor fault")):
        fields = ["verified sensor/tag meaning and engineering unit", "equipment identity and fault boundary",
                  "labelled fault ground truth or authoritative diagnostic criteria", "timestamped quality flags and operating context"]
        return _result("The available SteamGuard flags are heuristic candidates and cannot confirm the requested real fault. Missing fields: " + "; ".join(fields) + ".",
                       sources=["data/processed/steamguard/completed_detection_summary.json", "datasets/mappings/canonical_real_fields.json"],
                       provenance="REAL_MEASURED", limitations=["No fault labels or verified per-tag meanings validate operational fault claims."],
                       missing_fields=fields,
                       ingestion_action="Stage historian tags with authoritative equipment/meaning/unit definitions and quality metadata; register labelled fault records or approved diagnostic criteria, then review the mapping.",
                       mode="INSUFFICIENT_REAL_DATA")

    if any(word in text for word in ("dataset", "catalog", "checksum", "hash", "source files", "provenance inventory")) and not any(word in text for word in ("series", "latest", "observation", "evaluation", "metric", "capability", "supported")):
        return _catalog_answer()

    if any(word in text for word in ("model", "trained", "metrics", "evaluation", "prediction status", "electricity forecast", "mae", "rmse", "r-squared")):
        return _model_answer()

    if any(word in text for word in ("latest", "last stored", "recent", "observation", "series", "measured value")):
        requested = _requested_series(text)
        if requested:
            return _series_answer(*requested)
        if any(word in text for word in ("plant", "demand", "site")):
            return _plant_gap(demand=True)
        return _result("Name one audited dataset, canonical field or original source tag so I can retrieve the matching stored series.",
                       sources=["datasets/audits/dataset_inventory.json", "datasets/mappings/canonical_real_fields.json"],
                       limitations=["No series is selected from numeric shape or an inferred tag meaning."],
                       missing_fields=["an unambiguous audited dataset and mapped field"],
                       ingestion_action="Use a source-documented canonical field, or stage the dataset and submit authoritative semantic/unit mapping evidence.",
                       mode="INSUFFICIENT_REAL_DATA")

    if any(word in text for word in ("capability", "supported", "dataset integration", "what can", "available data")):
        matrix = build_capabilities()
        rows = matrix.get("features", [])
        lines = [f"{row['feature_id']}: {row['status']}" for row in rows]
        evidence = [{"feature_id": row["feature_id"], "status": row["status"], "audit_evidence": row.get("audit_evidence", []),
                     "verified_field_evidence": row.get("verified_field_evidence", []), "unit": "not applicable (capability state)",
                     "time_range": "current audit snapshot", "provenance": "AUDIT_DERIVED"} for row in rows]
        return _result("Current audit-derived capability states: " + "; ".join(lines) + ".", sources=matrix.get("generated_from", []) + ["datasets/audits/feature_capability_matrix.json"],
                       provenance="AUDIT_DERIVED", limitations=["Capability status does not imply live plant connection."],
                       evidence=evidence, mode="AUDIT_CAPABILITY_RETRIEVAL")

    if any(word in text for word in ("anomal", "fault", "sensor", "drift", "spike")):
        details, evidence = [], []
        for variant in ("completed", "uncompleted"):
            path = f"data/processed/steamguard/{variant}_detection_summary.json"
            summary = _json(path)
            details.append(f"{variant}: {summary.get('anomaly_event_count', 0)} anomaly candidates and {summary.get('sensor_fault_event_count', 0)} sensor-fault candidates")
            provenance = _json("data/processed/steamguard/provenance.json").get(variant, {})
            evidence.append({"source": path, "dataset_id": provenance.get("source_dataset", "scidata_boiler"),
                             "unit": "count (candidate events)", "time_range": summary.get("timestamp_range_source_local"),
                             "provenance": "REAL_MEASURED", "variant": variant,
                             "source_file": provenance.get("source_file"), "source_sha256": provenance.get("source_sha256")})
        return _result(". ".join(details) + ". These are heuristic candidates, not confirmed equipment faults; tag meanings and units remain unresolved.",
                       sources=["data/processed/steamguard/completed_detection_summary.json", "data/processed/steamguard/uncompleted_detection_summary.json",
                                "data/processed/steamguard/provenance.json"], provenance="REAL_MEASURED",
                       limitations=["Candidate counts do not establish fault labels or probabilities."], evidence=evidence, mode="MEASURED_REPORT_RETRIEVAL")

    if any(word in text for word in ("compatible", "compatibility", "recoverable", "recovery", "heat source", "heat load")):
        fields = ["identified measured source and load", "verified source/load temperatures and units",
                  "source capacity or flow and heat capacity", "load demand, aligned schedules and exchanger constraints"]
        return _result("Measured ThermoSync compatibility is unavailable because no complete verified source/load pair is registered.",
                       sources=["datasets/mappings/canonical_real_fields.json"], provenance="NONE",
                       limitations=["Synthetic compatibility reports are not retrieved by the operational Copilot."],
                       missing_fields=fields, mode="INSUFFICIENT_REAL_DATA")

    if any(word in text for word in ("optim", "allocation", "scenario", "external supply", "compare")):
        return _plant_gap(recovery=True)

    if any(word in text for word in ("forecast", "predict", "15-minute", "30-minute", "60-minute", "demand")):
        report = _json("data/processed/forecasting/data_suitability_assessment.json")
        return _result(f"Forecasting status is {report['status']}. {report['target_statement']} No plant-demand predictions are available.",
                       sources=["data/processed/forecasting/data_suitability_assessment.json", "datasets/docs/forecasting_phase7.md"],
                       limitations=["OpenML boiler output and UCI electricity are separate source-specific targets, not plant demand."],
                       missing_fields=["verified plant thermal/steam demand target", "documented unit", "timestamp/cadence and timezone semantics", "provenance and quality metadata"],
                       ingestion_action="Stage the plant historian demand series, attach authoritative target/unit/timebase documentation, review and promote its mapping before forecasting.",
                       mode="INSUFFICIENT_REAL_DATA")

    if any(word in text for word in ("quality", "missing", "unit", "fresh", "real", "provenance")):
        return _catalog_answer()

    docs = ["datasets/docs/steamguard_phase5.md", "datasets/docs/thermosync_phase6.md",
            "datasets/docs/forecasting_phase7.md", "datasets/docs/optimisation_phase8.md",
            "datasets/docs/PHASE13_REAL_DATA_INTEGRATION_REPORT.md"]
    terms = {term for term in text.split() if len(term) > 3}
    ranked = []
    for path in docs:
        content = (ROOT / path).read_text(encoding="utf-8")
        lines = [line.strip() for line in content.splitlines() if line.strip() and not line.startswith("#")]
        ranked.extend((sum(term in line.lower() for term in terms), path, line) for line in lines
                      if sum(term in line.lower() for term in terms) > 0)
    ranked.sort(key=lambda item: (-item[0], item[1], item[2]))
    selected = ranked[:3]
    if not selected:
        return _result("I could not find supported information for that question in the current audited catalogue, measured series, model evaluation reports or project documentation.",
                       limitations=["No plant facts are inferred from benchmark or synthetic records."], mode="INSUFFICIENT_REAL_DATA")
    return _result("Available documentation says: " + " ".join(item[2] for item in selected),
                   sources=sorted({item[1] for item in selected}), limitations=["Documentation retrieval does not establish unregistered measurements."],
                   evidence=[{"source": item[1], "unit": "not applicable (documentation statement)", "time_range": "documented scope",
                              "provenance": "PROJECT_DOCUMENTATION"} for item in selected], mode="DOCUMENTATION_RETRIEVAL")
