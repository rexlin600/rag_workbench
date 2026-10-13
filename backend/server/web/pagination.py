"""分页/排序（方案 B O6 / N5：过滤、分页、排序一律 query 参数）。

请求::

    GET /xxx?page=1&size=20&sort=-created_at

响应::

    { "items": [...], "total": 137, "page": 1, "size": 20 }

sort 列名白名单由调用方传入（防注入）；``-`` 前缀表示倒序。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel

T = TypeVar("T")

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 200


@dataclass(frozen=True)
class SortSpec:
    field: str
    descending: bool


class PaginationParams:
    """FastAPI 依赖：page/size/sort 查询参数 + 白名单校验。

    用法::

        @router.get("/items")
        async def list_items(
            paging: PaginationParams = Depends(pagination_deps(["created_at", "name"])),
        ):
            ...
    """

    def __init__(
        self,
        page: int,
        size: int,
        sort: list[str],
        allowed_sort_fields: tuple[str, ...],
    ) -> None:
        self.page = page
        self.size = size
        self.allowed_sort_fields = allowed_sort_fields
        self._sort_specs: list[SortSpec] = []
        for token in sort:
            token = token.strip()
            if not token:
                continue
            descending = token.startswith("-")
            field = token[1:] if descending else token.lstrip("+")
            if field not in allowed_sort_fields:
                from server.bootstrap.errors import invalid_request

                raise invalid_request(
                    f"不支持的排序字段: {field}（允许: {', '.join(allowed_sort_fields)}）"
                )
            self._sort_specs.append(SortSpec(field=field, descending=descending))

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size

    @property
    def sort_specs(self) -> list[SortSpec]:
        return list(self._sort_specs)


def pagination_deps(allowed_sort_fields: list[str] | tuple[str, ...] = ()):
    """构造 FastAPI Depends 用的可调用，绑定排序白名单。"""

    allowed = tuple(allowed_sort_fields)

    def _deps(
        page: int = Query(1, ge=1, description="页码（1 起）"),
        size: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE, description="每页条数"),
        sort: list[str] = Query([], description="排序字段，- 前缀倒序，可多列"),
    ) -> PaginationParams:
        return PaginationParams(page=page, size=size, sort=sort, allowed_sort_fields=allowed)

    return _deps


class Page(BaseModel, Generic[T]):
    """统一分页响应信封。"""

    items: list[T]
    total: int
    page: int
    size: int

    @classmethod
    def build(cls, items: list[T], total: int, params: PaginationParams) -> Page[T]:
        return cls(items=items, total=total, page=params.page, size=params.size)
