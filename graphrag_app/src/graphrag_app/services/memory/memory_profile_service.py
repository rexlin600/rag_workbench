"""
用户画像服务

维护 graphrag.user_memory_profiles 表：从 mem0 的长期记忆派生出轻量级的
用户画像 JSON 与渲染后的【用户画像】常驻上下文块（rendered_block），供检索
阶段快速注入（不再每次聚合 mem0 全量记忆）。

刷新逻辑保持纯粹：直接由 mem0.get_all 的记忆条目派生，不额外调用 LLM。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import select

from graphrag_app.models.user_memory_profile import UserMemoryProfile
from graphrag_app.services.base_service import BaseService

_DEFAULT_MAX_ITEMS = 20
_DEFAULT_MAX_CHARS = 800


class MemoryProfileService(BaseService):
    """用户画像缓存的读写。"""

    async def get_block(self, user_id: int) -> str:
        """快速路径：返回缓存的 rendered_block，未命中返回空串。"""
        if not user_id:
            return ""
        try:
            stmt = select(UserMemoryProfile).where(UserMemoryProfile.user_id == user_id)
            stmt = self.filter_not_deleted(stmt, UserMemoryProfile)
            row = (await self.session.execute(stmt)).scalar_one_or_none()
            if row and row.rendered_block:
                return row.rendered_block
        except Exception as exc:  # noqa: BLE001
            self.logger.warning("[用户画像] 读取失败 user_id=%s 错误=%s", user_id, exc)
        return ""

    @staticmethod
    def _render_block(facts: List[str], max_chars: int) -> str:
        if not facts:
            return ""
        lines = ["【用户画像】"]
        for fact in facts:
            candidate = "\n".join(lines + [f"- {fact}"])
            if len(candidate) > max_chars:
                break
            lines.append(f"- {fact}")
        if len(lines) == 1:
            return ""
        return "\n".join(lines)

    async def refresh_from_mem0(
        self,
        *,
        lt_cfg,
        user_id: int,
        mem0_service,
        embedding_override: Optional[Dict[str, Any]] = None,
        vector_db_override: Optional[Dict[str, Any]] = None,
        llm_override: Optional[Any] = None,
    ) -> None:
        """从 mem0 拉取全量记忆，派生画像 JSON + rendered_block 并 upsert。

        后台安全：任何异常仅记录，不抛出。
        """
        if not user_id:
            return
        try:
            max_items = int(getattr(lt_cfg, "profile_max_items", _DEFAULT_MAX_ITEMS) or _DEFAULT_MAX_ITEMS)
            max_chars = int(getattr(lt_cfg, "profile_max_chars", _DEFAULT_MAX_CHARS) or _DEFAULT_MAX_CHARS)

            memories = await mem0_service.get_all(
                lt_cfg=lt_cfg,
                user_id=user_id,
                top_k=max_items,
                embedding_override=embedding_override,
                vector_db_override=vector_db_override,
                llm_override=llm_override,
            )
            if not memories:
                self.logger.debug("[用户画像] get_all 返回空，跳过刷新 user_id=%s", user_id)
                return
            facts: List[str] = []
            for m in memories:
                text = (m.get("memory") or "").strip()
                if text:
                    facts.append(text)
                if len(facts) >= max_items:
                    break

            profile = {"facts": facts}
            rendered_block = self._render_block(facts, max_chars)

            stmt = select(UserMemoryProfile).where(UserMemoryProfile.user_id == user_id)
            stmt = self.filter_not_deleted(stmt, UserMemoryProfile)
            row = (await self.session.execute(stmt)).scalar_one_or_none()
            if row is None:
                row = UserMemoryProfile(
                    user_id=user_id,
                    profile=profile,
                    rendered_block=rendered_block,
                    version=1,
                )
                self.session.add(row)
            else:
                row.profile = profile
                row.rendered_block = rendered_block
                row.version = (row.version or 0) + 1
            await self.session.commit()
            self.logger.info("[用户画像] 刷新完成 user_id=%s facts=%d", user_id, len(facts))
        except Exception as exc:  # noqa: BLE001
            await self.session.rollback()
            self.logger.warning("[用户画像] 刷新失败 user_id=%s 错误=%s", user_id, exc)

    async def get_profile(self, user_id: int) -> Dict[str, Any]:
        """返回画像 JSON（含 rendered_block），未命中返回空结构。"""
        if not user_id:
            return {"profile": {}, "rendered_block": "", "version": 0}
        try:
            stmt = select(UserMemoryProfile).where(UserMemoryProfile.user_id == user_id)
            stmt = self.filter_not_deleted(stmt, UserMemoryProfile)
            row = (await self.session.execute(stmt)).scalar_one_or_none()
            if row:
                return {
                    "profile": row.profile or {},
                    "rendered_block": row.rendered_block or "",
                    "version": row.version or 1,
                }
        except Exception as exc:  # noqa: BLE001
            self.logger.warning("[用户画像] 读取画像失败 user_id=%s 错误=%s", user_id, exc)
        return {"profile": {}, "rendered_block": "", "version": 0}
