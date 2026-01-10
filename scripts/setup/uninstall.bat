@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

echo ==========================================
echo RAG Workbench 依赖卸载
echo ==========================================
echo ""
echo 将删除以下内容：
echo   - Python 虚拟环境 (api\.venv)
echo   - 依赖锁文件 (api\uv.lock)
echo   - Web 依赖 (web\node_modules)
echo   - npm 锁文件 (web\package-lock.json)
echo ""

set "SCRIPT_DIR=%~dp0"
pushd "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"
popd

set /p confirm="确认卸载？(输入 Y 继续): "
if /i not "%confirm%"=="Y" (
    echo 已取消卸载
    pause
    exit /b 0
)

echo ""
echo 开始卸载...
echo ""

cd /d "%PROJECT_ROOT%\api"
if exist ".venv" (
    echo 删除 api\.venv...
    rmdir /s /q .venv
    echo 已删除 api\.venv
) else (
    echo api\.venv 不存在，跳过
)

if exist "uv.lock" (
    echo 删除 api\uv.lock...
    del /q uv.lock
    echo 已删除 api\uv.lock
) else (
    echo api\uv.lock 不存在，跳过
)

cd /d "%PROJECT_ROOT%\web"
if exist "node_modules" (
    echo 删除 web\node_modules...
    rmdir /s /q node_modules
    echo 已删除 web\node_modules
) else (
    echo web\node_modules 不存在，跳过
)

if exist "package-lock.json" (
    echo 删除 web\package-lock.json...
    del /q package-lock.json
    echo 已删除 web\package-lock.json
) else (
    echo web\package-lock.json 不存在，跳过
)

echo ""
echo ==========================================
echo 卸载完成！
echo ==========================================
echo ""
echo 重新安装请运行: scripts\setup\install.bat
echo ""

endlocal
pause
