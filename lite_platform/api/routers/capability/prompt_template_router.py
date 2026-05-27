"""GET /api/v1/capability/prompt-templates/{id}"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_session
from models.prompt_template import PromptTemplate

router = APIRouter(tags=["capability-prompt-template"])


@router.get("/prompt-templates/{template_id}")
async def get_prompt_template(template_id: int, session: AsyncSession = Depends(get_session)):
    stmt = select(PromptTemplate).where(
        PromptTemplate.id == template_id,
        PromptTemplate.deleted_flag == False,
    )
    row = (await session.execute(stmt)).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail=f"PromptTemplate id={template_id} not found")
    return {
        "id": row.id,
        "template_code": row.template_code,
        "template_name": row.template_name,
        "template_type": row.template_type,
        "language": row.language,
        "version": row.version,
        "system_prompt": row.system_prompt,
        "user_prompt_template": row.user_prompt_template,
        "variables": dict(row.variables or {}),
        "example_input": row.example_input,
        "example_output": row.example_output,
        "is_default": row.is_default,
        "is_system": row.is_system,
        "description": row.description,
        "is_enabled": row.is_enabled,
        "deleted_flag": row.deleted_flag,
    }
