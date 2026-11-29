from typing import Any

from pydantic import BaseModel, Field


class ListRootsArgs(BaseModel):
    device_id: str = Field(min_length=1, max_length=36)


class RootArgs(BaseModel):
    device_id: str = Field(min_length=1, max_length=36)
    root_id: str = Field(min_length=1, max_length=120)


class ListArgs(RootArgs):
    path: str = "."
    query: str = ""
    extensions: list[str] = Field(default_factory=list)
    max_results: int = Field(default=200, ge=1, le=500)
    max_depth: int = Field(default=5, ge=0, le=20)


class SearchArgs(ListArgs):
    pass


class MetadataArgs(RootArgs):
    path: str = Field(min_length=1)


class Operation(BaseModel):
    action: str
    source: str | None = None
    destination: str


class OperationsArgs(RootArgs):
    operations: list[Operation] = Field(min_length=1, max_length=500)


class DeleteExpectation(BaseModel):
    path: str = Field(min_length=1, max_length=512)
    checksum: str = Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")
    size: int = Field(ge=0)


class DeleteArgs(RootArgs):
    paths: list[str] = Field(min_length=1, max_length=10)
    confirm_bulk: bool = False
    expected: list[DeleteExpectation] | None = None


class UndoRecord(BaseModel):
    action: str
    source: str | None = None
    destination: str | None = None
    path: str | None = None
    checksum: str | None = None


class RestoreArgs(RootArgs):
    records: list[UndoRecord] = Field(min_length=1, max_length=10)


class SystemArgs(BaseModel):
    device_id: str = Field(min_length=1, max_length=36)


def operation_dicts(args: OperationsArgs) -> list[dict[str, Any]]:
    return [operation.model_dump(exclude_none=True) for operation in args.operations]
