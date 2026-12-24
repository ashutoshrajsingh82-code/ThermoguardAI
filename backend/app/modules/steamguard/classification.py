"""Pluggable fault-classification contract with provenance and label gates."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class Classifier(Protocol):
    def predict(self, features: dict[str, float]) -> str: ...


@dataclass
class FaultClassifier:
    """Classifier slot; refuses predictions without documented labels and origin."""
    model: Classifier | None = None
    model_metadata: dict[str, Any] | None = None

    def classify(self, features: dict[str, float], *, provenance_label: str,
                 labels_documented: bool) -> dict[str, Any]:
        if provenance_label not in {"REAL_MEASURED", "SIMULATED_BENCHMARK", "DIGITAL_TWIN_SYNTHETIC"}:
            return {"status": "UNAVAILABLE", "reason": "Unknown data provenance label.", "classification": None}
        if self.model is None:
            return {"status": "UNAVAILABLE", "reason": "No fault-classification model is registered.",
                    "classification": None, "provenance_label": provenance_label}
        if not labels_documented:
            return {"status": "UNAVAILABLE", "reason": "Training labels are not documented; prediction is gated.",
                    "classification": None, "provenance_label": provenance_label}
        metadata = self.model_metadata or {}
        if metadata.get("training_provenance") != provenance_label:
            return {"status": "UNAVAILABLE", "reason": "Model training provenance does not match input provenance.",
                    "classification": None, "provenance_label": provenance_label}
        return {"status": "CLASSIFIED", "classification": self.model.predict(features),
                "provenance_label": provenance_label, "model_metadata": metadata}
