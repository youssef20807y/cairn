"""The one error shape this API returns."""
from dataclasses import dataclass


@dataclass
class ApiError(Exception):
    code: str
    message: str
    status: int = 400

    def to_body(self) -> dict:
        return {"error": {"code": self.code, "message": self.message}}
