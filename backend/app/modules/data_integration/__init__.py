"""Source-specific, provenance-preserving real dataset adapters."""

from .service import (DatasetIntegrityError, DatasetNotFoundError,
                      UnsupportedSeriesError, build_catalog, build_capabilities,
                      read_canonical_series)

__all__ = ["DatasetIntegrityError", "DatasetNotFoundError", "UnsupportedSeriesError",
           "build_catalog", "build_capabilities", "read_canonical_series"]
