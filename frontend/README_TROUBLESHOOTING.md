# 前端问题排查指南

## ESLint 缓存权限问题

### 问题
```
[eslint] EACCES: permission denied, mkdir '/path/to/node_modules/.cache'
```

### 解决方案

#### 方案 1：使用启动脚本（推荐）

```bash
cd frontend
./start.sh
```

启动脚本会自动设置环境变量并处理权限问题。

#### 方案 2：手动设置环境变量

```bash
cd frontend
export ESLINT_CACHE_DIR=/tmp/eslint-cache
npm start
```

#### 方案 3：修复 node_modules/.cache 权限

```bash
cd frontend
sudo chmod -R 777 node_modules/.cache
# 或者
chmod -R 777 node_modules/.cache
```

#### 方案 4：删除缓存目录重新创建

```bash
cd frontend
rm -rf node_modules/.cache
mkdir -p node_modules/.cache
chmod -R 777 node_modules/.cache
npm start
```

#### 方案 5：临时禁用 ESLint（不推荐）

如果以上方案都不行，可以临时禁用 ESLint：

```bash
cd frontend
DISABLE_ESLINT_PLUGIN=true npm start
```

或者在 `package.json` 中修改：

```json
{
  "scripts": {
    "start": "DISABLE_ESLINT_PLUGIN=true react-scripts start"
  }
}
```

## 其他常见问题

### 端口被占用

```bash
# 查找占用 3000 端口的进程
lsof -ti:3000

# 杀死进程
kill -9 $(lsof -ti:3000)
```

### 依赖安装失败

```bash
# 清理缓存
npm cache clean --force

# 删除 node_modules 重新安装
rm -rf node_modules package-lock.json
npm install
```

### 网络问题

```bash
# 使用国内镜像
npm config set registry https://registry.npmmirror.com

# 或使用 yarn
yarn install
```
