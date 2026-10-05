"""检索模式路由器（规划器路由）——按问题特征自动选检索模式。

G4「规划器路由」交付：检索模式一等公民原则下，规划器在请求未显式指定
模式时按问题特征路由模式；显式请求 > 路由 > 编排默认。

策略（对齐实测证据，保守路由）：
- 宏观/全局题（概括、综述、趋势、主题…）→ ``global``：图全局检索的
  召回面（双层关键词 → 实体/关系向量行）覆盖语料级主题（全局题集实测
  28/29 命中）；
- 关系/多跳题（X 与 Y、为什么、因果…）→ ``graph``：双图路互补
  （链接失败由 global 路兜底），图谱检索是图路主推形态；
- 桥接指代题（「X 所在/所属/参加的**那**场/项/个…」定语链）→ ``mix``：
  答案块与问句锚点无词面关联（向量难题集构造口径），纯向量召回不足、
  纯图单模链接覆盖不稳，mix 实测 CR 0.800 与 hybrid 持平且零退步、
  显著高于 graph 单模 0.600（run 151-154，2026-10-04）；
- 不确定/普通事实题 → 不路由（返回 None，跟随编排默认 hybrid——
  v2 基线口径，纯图路在单跳细节题上显著弱于 hybrid，不做激进路由）；
- 不产生 vector（被 hybrid 严格占优）。

路由值仍走 ``build_mode_context`` 的可用性收缩与 fail-open（图产物缺失
自动收缩回 hybrid），路由器本身零 LLM 往返（首 Token 延迟不受影响）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

# 宏观/全局信号：语料级主题、概括、全景类问题 → global
_MACRO_PATTERN = re.compile(
    r"(概括|总结|综述|概述|梳理|全景|全貌|宏观|主题有哪些|有哪些主题|哪些主题|主要主题"
    r"|主要涉及|发展趋势|发展历程|演变|整体情况|热点|格局|全库|全局)"
)
# 关系/多跳信号：实体间关系、因果、机制类问题 → graph（双图路互补）
_RELATIONAL_PATTERN = re.compile(
    r"(之间|两者|二者的关系|他们的关系|它们的关系|有什么关系|什么关系|关联"
    r"|为什么|为何|原因是什么|原因|因果|导致了|如何影响|互相影响|相互影响|带来什么影响|影响如何)"
)
# 桥接指代信号：间接指代定语链——问句只锚定首实体，桥接/终点实体以
# 类属槽位（「所在的国家/所属的团队」）或特指标记（「的那场/那项」）引出，
# 答案块与锚点无词面关联。实测（2026-10-04）：向量难题集召回 13/25、
# Golden V4 单跳误报 0/100——规则保守，长尾句式（「其影响的一个省份」类）
# 留默认 → mix
_BRIDGING_PATTERN = re.compile(
    r"(所在|所属|隶属|任职|担任|参加|主办|推出|发布|投资|捐赠|管辖|就读|执掌|率领"
    r"|故里|发生地|举办地|所在地)"
    r"[的]?"
    r"[^。？?!,，]{0,8}"
    r"(国家|省份|城市|大洲|团队|组织|机构|部门|队伍|公司|集团|代表团|基金会"
    r"|会议|赛事|运动会|项目|活动|学校|大学|银行|部队|警方|政府|建筑|场馆"
    r"|阵营|政党|条约|协议|那个|那场|那项|那届|那次|那家|那支)"
)


@dataclass(frozen=True)
class ModeRoute:
    """一次路由决策：模式 + 命中规则 + 中文原因（trace / 评测档案用）。"""

    mode: str
    rule: str
    reason: str


def is_macro_question(question: str) -> bool:
    """宏观/聚合类问句判定（词表唯一源）：路由与查询分解共用。"""
    return bool(_MACRO_PATTERN.search(question or ""))


def route_retrieval_mode(
    question: str, mode_routing: Any
) -> Optional[ModeRoute]:
    """按问题特征路由检索模式。

    - ``mode_routing`` 未配置或 ``enabled=False`` → None（功能关闭）；
    - 问句为空 / 无规则命中 → None（跟随编排默认）；
    - 命中多类信号时按 宏观 > 关系 顺序取首个（宏观题的语料面优先）。
    """
    if mode_routing is None or not getattr(mode_routing, "enabled", False):
        return None
    text = (question or "").strip()
    if not text:
        return None
    if _MACRO_PATTERN.search(text):
        return ModeRoute(
            mode="global",
            rule="macro_summary",
            reason="问题含宏观/全局信号，路由到图全局检索",
        )
    if _RELATIONAL_PATTERN.search(text):
        return ModeRoute(
            mode="graph",
            rule="relational_multihop",
            reason="问题含关系/多跳信号，路由到图谱检索（双路互补）",
        )
    if _BRIDGING_PATTERN.search(text):
        return ModeRoute(
            mode="mix",
            rule="bridging_reference",
            reason="问题含桥接指代链（间接指代的多跳结构），路由到综合检索（向量+图路互补）",
        )
    return None
