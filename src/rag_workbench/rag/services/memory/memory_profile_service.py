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

from rag_workbench.rag.models.user_memory_profile import UserMemoryProfile
from rag_workbench.services.base_service import BaseService

_DEFAULT_MAX_ITEMS = 20
_DEFAULT_MAX_CHARS = 800

PROFILE_SYSTEM_PROMPT = """你是用户画像分析助手。请根据给定的多条用户长期记忆（碎片化事实），进行去重、过滤、分类与归纳整理，总结提炼出 3-5 条高度精炼的用户画像特质或核心事实背景。
要求：
1. 语言极其简练，条理清晰，每条以“ - ”开头。
2. 合并重复、相似或过于琐碎的碎片记忆，提炼出更高层面的用户特征或设定。
3. 严格基于输入记忆，不得凭空捏造事实。
4. 只返回画像列表本身，不要包含任何引导语、过渡句或多余的标点符号。"""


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

            # 引入大模型进行去重和总结提炼，如果失败或未配置 LLM，则优雅降级为原始记忆列表
            summarized_facts: List[str] = []
            if facts:
                try:
                    from rag_workbench.rag.services.configuration.llm_config_service import LLMConfigService
                    from rag_workbench.engine.llm.runnable import LLMRunnable
                    from rag_workbench.engine.llm.types import build_messages

                    llm_config = None
                    llm_config_id = getattr(lt_cfg, "llm_config_id", None)
                    if llm_config_id:
                        llm_config = await LLMConfigService(self.session).get_by_id(llm_config_id)
                    if llm_config is None:
                        llm_config = llm_override

                    if llm_config:
                        facts_text = "\n".join([f"- {f}" for f in facts])
                        messages = build_messages(
                            PROFILE_SYSTEM_PROMPT,
                            f"以下是收集到的用户长期记忆片段：\n{facts_text}\n\n请总结提炼用户画像："
                        )
                        response = await LLMRunnable(llm_config).ainvoke(messages)
                        llm_out = (response.content or "").strip()
                        if llm_out:
                            for line in llm_out.split("\n"):
                                line = line.strip()
                                # 剥离前导的列表符
                                if line.startswith("-") or line.startswith("*"):
                                    line = line[1:].strip()
                                elif line and line[0].isdigit() and (line[1:].startswith(".") or line[1:].startswith("、")):
                                    parts = line.split(".", 1) if "." in line else line.split("、", 1)
                                    line = parts[1].strip()
                                if line:
                                    summarized_facts.append(line)
                except Exception as llm_exc:
                    self.logger.warning("[用户画像] 调用大模型提炼画像失败，将降级使用原始记忆: %s", llm_exc)

            final_facts = summarized_facts if summarized_facts else facts
            profile = {"facts": final_facts}
            rendered_block = self._render_block(final_facts, max_chars)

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
            self.logger.info("[用户画像] 刷新完成 user_id=%s facts=%d", user_id, len(final_facts))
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
