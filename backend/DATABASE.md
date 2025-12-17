# 数据库使用指南

## 概述

项目已集成 MySQL 数据库支持，使用 SQLAlchemy ORM 框架进行数据库操作。

## 配置

数据库配置通过环境变量设置，在 `.env` 文件中配置：

```env
# MySQL 数据库配置
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_password
DB_NAME=rag_workbench
DB_CHARSET=utf8mb4

# 数据库连接池配置（可选）
DB_POOL_SIZE=5
DB_MAX_OVERFLOW=10
DB_POOL_RECYCLE=3600
DB_ECHO=false  # 是否打印SQL语句（调试用）
```

## 创建数据库

首先需要在 MySQL 中创建数据库：

```sql
CREATE DATABASE rag_workbench CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

## 使用方式

### 1. 创建模型

在 `app/models/` 目录下创建模型文件，继承 `BaseModel`：

```python
from sqlalchemy import Column, String, Integer
from app.models.base import BaseModel

class UserModel(BaseModel):
    username = Column(String(255), nullable=False, unique=True)
    email = Column(String(255), nullable=False, unique=True)
    age = Column(Integer, nullable=True)
```

### 2. 在路由中使用数据库

在 API 路由中使用 `get_db` 依赖注入获取数据库会话：

```python
from fastapi import Depends, APIRouter
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.example import ExampleModel

router = APIRouter()

@router.get("/items")
def get_items(db: Session = Depends(get_db)):
    """获取所有项目"""
    items = db.query(ExampleModel).all()
    return [item.to_dict() for item in items]

@router.post("/items")
def create_item(name: str, db: Session = Depends(get_db)):
    """创建新项目"""
    item = ExampleModel(name=name)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item.to_dict()
```

### 3. 数据库初始化

应用启动时会自动：
1. 检查数据库连接
2. 创建所有表（如果不存在）

如果需要手动初始化，可以调用：

```python
from app.database import init_db
init_db()
```

## 模型基类功能

`BaseModel` 提供了以下功能：

- **自动字段**：
  - `id`: 主键，自增
  - `created_at`: 创建时间
  - `updated_at`: 更新时间

- **自动表名**：从类名自动生成表名（驼峰转下划线）

- **便捷方法**：
  - `to_dict()`: 将模型转换为字典

## 注意事项

1. **导入模型**：在 `app/models/__init__.py` 中导入所有模型，确保 SQLAlchemy 能够发现它们：

```python
from app.models.example import ExampleModel
from app.models.user import UserModel
# ... 其他模型
```

2. **事务管理**：使用 `db.commit()` 提交事务，`db.rollback()` 回滚事务

3. **连接池**：数据库连接使用连接池管理，无需手动管理连接

4. **字符集**：默认使用 `utf8mb4` 字符集，支持完整的 Unicode 字符（包括 emoji）

## 示例

查看 `app/models/example.py` 了解完整的模型示例。
