# Dataset Registration and Audit Pipeline

## Staging a new dataset

Use the project interpreter and send one or more original files to the staging audit. It reads the files without changing them or copying them into production `data/raw/` or `data/processed/`:

```powershell
.\.venv\Scripts\python.exe -m datasets.scripts.stage_audit `
  --dataset-id new_dataset_id `
  --source D:\incoming\sample.csv `
  --source-uri https://example.org/dataset `
  --license "CC BY 4.0" `
  --origin REAL_MEASURED `
  --provenance-evidence "dataset documentation, section 2" `
  --reviewed-by "reviewer-id" `
  --output-dir data/staging/audits
```

The classified origin remains `UNKNOWN_PENDING_REVIEW` unless both provenance evidence and reviewer ID are supplied. Those fields document an accountable review; they do not prove the source's claims automatically. The staging output directory refuses to overwrite any existing report.

The command writes separate source inventory, checksum, schema, timestamp/cadence, missingness, field mapping, provenance classification, and capability reports, plus a bundle index. CSV/text/XLSX and ZIP contents are audited where supported. Schema reports include dimensions, headers, dtypes, sample rows, duplicates and descriptive summaries. Timestamp candidates are reported with parse coverage, order, duplicates, timezone status and observed interval counts. Missingness is reported by table and column.

## Mapping review contract

Numeric values and plausible names are never a semantic or unit mapping. An optional reviewed mapping JSON uses this shape:

```json
{
  "fields": [
    {
      "source_column": "documented_source_header",
      "canonical_field": "approved_canonical_name",
      "meaning": "meaning stated by authoritative source documentation",
      "unit": "source-documented unit",
      "unit_status": "source_documented",
      "semantic_evidence": {"source": "documentation.pdf", "locator": "page 8, table 2"},
      "unit_evidence": {"source": "documentation.pdf", "locator": "page 8, table 2"},
      "reviewed_by": "reviewer-id",
      "capability_ids": []
    }
  ]
}
```

The pipeline verifies that the header exists in the audited schema and that semantic evidence, unit evidence and a reviewer are present before it records `VERIFIED_DOCUMENTED`. It does not verify the truth of an arbitrary evidence citation; promotion still requires a human review of the cited source. Missing, unresolved, or unsupported evidence remains `UNVERIFIED_PENDING_REVIEW`.

## Promotion and dashboard behavior

Staging audits are discovered by the local dataset catalogue and shown as staged registrations. They are deliberately excluded from production capabilities. After reviewing source provenance, schema, field meanings/units, timestamps, data quality and license, an operator can separately add the dataset to the active dataset registry and canonical mapping, then run the normal audit/report process. The dashboard's active capability matrix is derived from active dataset audits and mapping evidence. `REAL_DATA_READY` requires explicit feature field requirements and all required source-documented mappings; staged files and numeric columns cannot satisfy that gate by themselves.

Staging capability reports include every known capability, but mark fields supported only as `STAGING_EVIDENCE_ONLY`; they never mark a capability `REAL_DATA_READY`.
