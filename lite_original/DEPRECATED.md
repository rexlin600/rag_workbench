# ⚠️  IMPORTANT NOTICE - 已废弃

**This directory is kept for historical reference only and is NO LONGER MAINTAINED.**
**本目录仅作为历史参考保留，不再维护。**

## Current Status

The original monolithic RAG Workbench application in this directory has been **refactored into a microservices architecture**.
原始的单体 RAG Workbench 应用已**重构为微服务架构**。

## New Architecture

The codebase has been split into two independent services:
代码库已拆分为两个独立服务：

1. **lite_platform** - Platform Service (Port 8081)
   - LLM/Embedding/Rerank Configuration Management
   - Document Management
   - Vector Database Management
   - User Authentication
   - 平台能力中心：LLM/嵌入/重排序配置管理

2. **lite_graphrag_app** - RAG Application Service (Port 8080)
   - Chat & Conversation Management
   - RAG Query Orchestration
   - Retrieval & Evaluation
   - RAG 应用：对话管理、检索编排、评估能力

## Migration Path

- For new features, please work in the new microservices directories: `lite_platform/` and `lite_graphrag_app/`
- 新功能请在新的微服务目录中开发：`lite_platform/` 和 `lite_graphrag_app/`

- Bug fixes should be applied to the new architecture, not this monolithic codebase
- Bug 修复应应用于新架构，而非此单体代码库

- Refer to this directory only for understanding the original implementation patterns
- 仅在理解原始实现模式时参考此目录

## Documentation

See the main repository README for the new microservices architecture:
请参阅主仓库 README 了解新的微服务架构：

```bash
cd rag_workbench
cat README.md
```

## Timeline

- **Deprecated**: 2026-05-27
- **Reason**: Architecture refactoring to microservices for better scalability and maintainability
- **原因**: 架构重构为微服务，提高可扩展性和可维护性

---

**Please DO NOT make any changes to the code in this directory.**
**请勿修改本目录中的任何代码。**

For ongoing development, see: `/lite_platform/` and `/lite_graphrag_app/`
进行开发，请参阅：`/lite_platform/` 和 `/lite_graphrag_app/`
