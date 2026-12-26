"""Formats d'entrée et de sortie de l'API (Pydantic)."""
from typing import Literal

from pydantic import BaseModel, Field


class AnalysisOut(BaseModel):
    id: str
    filename: str
    profile: dict
    report: str


class QuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class AnswerOut(BaseModel):
    answer: str


Operator = Literal[
    "eq", "ne", "gt", "gte", "lt", "lte", "contains", "matches", "in", "isna", "notna"
]
AggOp = Literal["sum", "mean", "median", "min", "max", "count", "nunique", "std"]
Bucket = Literal["hour", "day", "week", "month", "quarter", "year"]


class QueryRowsArgs(BaseModel):
    column: str = Field(min_length=1)
    operator: Operator
    value: str | float | list[str | float] | None = None
    limit: int = Field(default=20, ge=1, le=100)


class AggregateArgs(BaseModel):
    column: str = Field(min_length=1)
    op: AggOp
    group_by: str | None = None
    bucket: Bucket | None = None


class HistogramArgs(BaseModel):
    column: str = Field(min_length=1)
    bins: int = Field(default=10, ge=2, le=50)


class ValueCountsArgs(BaseModel):
    column: str = Field(min_length=1)
    top: int = Field(default=5, ge=1, le=20)


class DescribeDatasetArgs(BaseModel):
    sample_rows: int = Field(default=5, ge=1, le=20)
    max_columns: int = Field(default=60, ge=1, le=200)
