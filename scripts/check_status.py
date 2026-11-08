# check_status.py
# 检查项目状态和配置

import os
import sys

def main():
    print("="*60)
    print("项目状态检查")
    print("="*60)

    # 1. 检查项目目录
    print("\n1. 项目目录结构检查")
    print("-"*60)

    required_dirs = [
        'data/raw',
        'data/processed',
        'factors',
        'utils',
        'analysis',
        'backtest',
        'visualization',
        'notebooks',
        'results/figures',
        'results/reports',
        'models',
        'risk_model',
        'ml'
    ]

    for dir_path in required_dirs:
        exists = "✅" if os.path.exists(dir_path) else "❌"
        print(f"{exists} {dir_path}")

    # 2. 检查配置文件
    print("\n2. 配置文件检查")
    print("-"*60)

    required_files = [
        'config.py',
        'requirements.txt',
        'tests/test_env.py',
        'tests/test_tushare.py',
        'requirements-industry.lock.txt',
        'README.md',
        '.gitignore'
    ]

    for file_path in required_files:
        exists = "✅" if os.path.exists(file_path) else "❌"
        print(f"{exists} {file_path}")

    # 3. 检查Token配置
    print("\n3. Tushare Token配置检查")
    print("-"*60)

    try:
        from config import TUSHARE_TOKEN
        if not TUSHARE_TOKEN:
            print("⚠️  Token未配置")
            print("   请设置 TUSHARE_TOKEN 环境变量")
        else:
            print("✅ Token环境变量已配置（不显示内容）")
    except ImportError:
        print("❌ config.py 文件缺失")
    except Exception as e:
        print(f"❌ 读取Token失败: {e}")

    # 4. 检查Python环境
    print("\n4. Python环境检查")
    print("-"*60)
    print(f"Python版本: {sys.version}")
    print(f"Python路径: {sys.executable}")

    # 5. 检查依赖包
    print("\n5. 核心依赖包检查")
    print("-"*60)

    core_packages = [
        'pandas',
        'numpy',
        'scipy',
        'tushare',
        'akshare',
        'backtrader',
        'matplotlib',
        'seaborn',
        'statsmodels',
        'sklearn',
        'jupyter'
    ]

    installed_count = 0
    for package in core_packages:
        try:
            __import__(package)
            print(f"✅ {package}")
            installed_count += 1
        except ImportError:
            print(f"❌ {package} - 未安装")

    print("\n" + "="*60)
    print(f"依赖包安装进度: {installed_count}/{len(core_packages)}")
    print("="*60)

    # 6. 总结
    print("\n📊 状态总结")
    print("-"*60)

    if installed_count == len(core_packages):
        if TUSHARE_TOKEN != "your_tushare_token_here":
            print("🎉 项目配置完成！可以开始开发了！")
            print("\n下一步：")
            print("  python test_tushare.py  # 测试Tushare连接")
        else:
            print("⚠️  项目基本配置完成，但需要配置 Tushare Token")
            print("\n下一步：")
            print("  1. 在 config.py 中配置你的 Tushare Token")
            print("  2. 运行: python test_tushare.py")
    else:
        print(f"⏳ 依赖包安装中... ({installed_count}/{len(core_packages)})")
        print("\n等待安装完成后，重新运行此脚本检查状态")
        print("命令: python check_status.py")

    print("\n" + "="*60)


if __name__ == "__main__":
    main()
