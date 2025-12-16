# 前端热重载配置

## 自动刷新功能

React 开发服务器默认支持热重载（Hot Module Replacement, HMR），修改代码后会自动刷新页面。

### 确保热重载正常工作

1. **使用正确的启动命令**
   ```bash
   npm start
   # 或
   ./start.sh
   ```

2. **检查浏览器控制台**
   - 应该看到 "Fast Refresh" 相关的消息
   - 如果看到错误，检查网络连接和端口

3. **如果热重载不工作**
   - 检查浏览器是否禁用了 JavaScript
   - 检查防火墙是否阻止了 WebSocket 连接
   - 尝试硬刷新：`Ctrl+Shift+R` (Windows/Linux) 或 `Cmd+Shift+R` (Mac)

### 环境变量

已创建 `.env.development` 文件（如果被 gitignore 过滤，可以手动创建）：

```
FAST_REFRESH=true
WDS_SOCKET_HOST=localhost
WDS_SOCKET_PORT=3000
ESLINT_CACHE_DIR=/tmp/eslint-cache
```

### 热重载特性

- **组件更新**：修改组件代码后，页面会自动更新，保持组件状态
- **样式更新**：修改 CSS 后立即生效
- **状态保持**：组件状态在更新时会被保留

### 故障排查

如果热重载不工作：

1. **检查端口**
   ```bash
   lsof -i :3000
   ```

2. **清除缓存**
   ```bash
   rm -rf node_modules/.cache
   npm start
   ```

3. **重启开发服务器**
   ```bash
   # 停止当前服务 (Ctrl+C)
   npm start
   ```
