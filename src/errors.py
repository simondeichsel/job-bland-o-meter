"""One error type for the whole pipeline. Codes are the ones listed in contracts.md."""

from __future__ import annotations

ERROR_CODES = {
    "INPUT_MISSING_FIELD",
    "INPUT_INVALID_TYPE",
    "INPUT_INVALID_VALUE",
    "INPUT_TOO_SHORT",
    "DUPLICATE_SOURCE_RECORD",
    "SOURCE_API_ERROR",
    "LLM_INVALID_JSON",
    "LLM_MISSING_FIELD",
    "LLM_INVALID_VALUE",
    "LLM_QUOTE_NOT_IN_SOURCE",
    "LLM_FACT_MISMATCH",
    "LLM_API_ERROR",
    "OUTPUT_INVALID_ROW",
    "DEST_AUTH_ERROR",
    "DEST_API_ERROR",
}


class IntegrationError(Exception):
    """A rejection with a contract error code, the record it is about and the field that failed."""

    def __init__(self, code: str, message: str, job_id: str | None = None, field: str | None = None):
        if code not in ERROR_CODES:
            raise ValueError(f"Unknown error code {code!r}; add it to contracts.md first")
        self.code = code
        self.message = message
        self.job_id = job_id
        self.field = field
        super().__init__(str(self))

    def __str__(self) -> str:
        where = []
        if self.job_id:
            where.append(f"job {self.job_id}")
        if self.field:
            where.append(f"field '{self.field}'")
        prefix = f"[{self.code}]" + (f" {', '.join(where)}:" if where else "")
        return f"{prefix} {self.message}"

    def to_dict(self) -> dict:
        return {"code": self.code, "job_id": self.job_id, "field": self.field, "message": self.message}
