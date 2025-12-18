"""
业务数据相关 API 接口
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.item import Item, ItemCreate, ItemUpdate, ItemRead
from app.utils.logger import setup_logger

logger = setup_logger(__name__)

router = APIRouter(prefix="/items", tags=["items"])


@router.post("/", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
async def create_item(
    item_data: ItemCreate,
    session: AsyncSession = Depends(get_session),
):
    """
    创建新的业务数据
    """
    new_item = Item(
        title=item_data.title,
        description=item_data.description,
        is_active=item_data.is_active,
        owner_id=item_data.owner_id,
    )
    session.add(new_item)
    await session.commit()
    await session.refresh(new_item)

    logger.info(f"创建新业务数据: {new_item.title}")
    return new_item


@router.get("/", response_model=List[ItemRead])
async def get_items(
    skip: int = 0,
    limit: int = 100,
    owner_id: Optional[int] = None,
    session: AsyncSession = Depends(get_session),
):
    """
    获取业务数据列表
    """
    statement = select(Item)
    if owner_id:
        statement = statement.where(Item.owner_id == owner_id)

    result = await session.execute(statement.offset(skip).limit(limit))
    items = result.scalars().all()
    return items


@router.get("/{item_id}", response_model=ItemRead)
async def get_item(
    item_id: int,
    session: AsyncSession = Depends(get_session),
):
    """
    根据 ID 获取业务数据
    """
    result = await session.execute(select(Item).where(Item.id == item_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="业务数据不存在"
        )
    return item


@router.put("/{item_id}", response_model=ItemRead)
async def update_item(
    item_id: int,
    item_data: ItemUpdate,
    session: AsyncSession = Depends(get_session),
):
    """
    更新业务数据
    """
    result = await session.execute(select(Item).where(Item.id == item_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="业务数据不存在"
        )

    # 更新字段
    update_data = item_data.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(item, field, value)

    session.add(item)
    await session.commit()
    await session.refresh(item)

    logger.info(f"更新业务数据: {item.title}")
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(
    item_id: int,
    session: AsyncSession = Depends(get_session),
):
    """
    删除业务数据
    """
    result = await session.execute(select(Item).where(Item.id == item_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="业务数据不存在"
        )

    await session.delete(item)
    await session.commit()

    logger.info(f"删除业务数据: {item.title}")
