@echo off
REM 股票多因子选股策略项目启动脚本

echo ======================================
echo 股票多因子选股策略项目
echo ======================================
echo.

REM 检查虚拟环境是否存在
if not exist "%USERPROFILE%\quant_strategy\Scripts\activate.bat" (
    echo [错误] 虚拟环境未找到
    echo 请先运行环境配置步骤
    pause
    exit /b 1
)

REM 激活虚拟环境
call %USERPROFILE%\quant_strategy\Scripts\activate.bat

echo [信息] 虚拟环境已激活
echo.

REM 显示菜单
:menu
echo 请选择操作：
echo 1. 测试环境配置
echo 2. 测试Tushare连接
echo 3. 启动Jupyter Notebook
echo 4. 退出
echo.
set /p choice="请输入选项 (1-4): "

if "%choice%"=="1" (
    python test_env.py
    echo.
    pause
    goto menu
)

if "%choice%"=="2" (
    python test_tushare.py
    echo.
    pause
    goto menu
)

if "%choice%"=="3" (
    echo 启动Jupyter Notebook...
    jupyter notebook
    goto menu
)

if "%choice%"=="4" (
    echo 退出程序
    exit /b 0
)

echo [错误] 无效的选项
goto menu
