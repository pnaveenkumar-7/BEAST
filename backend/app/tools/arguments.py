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


class SystemArgs(BaseModel):
    device_id: str = Field(min_length=1, max_length=36)


def operation_dicts(args: OperationsArgs) -> list[dict[str, Any]]:
    return [operation.model_dump(exclude_none=True) for operation in args.operations]
