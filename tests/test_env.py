# test_env.py
# 测试环境配置是否成功

import sys



def main():
    print("="*60)
    print("环境测试")
    print("="*60)
    print(f"\nPython版本: {sys.version}")
    print(f"Python路径: {sys.executable}\n")

    # 测试核心依赖包
    packages_to_test = [
        ('pandas', 'pd'),
        ('numpy', 'np'),
        ('scipy', None),
        ('tushare', 'ts'),
        ('backtrader', 'bt'),
        ('matplotlib', None),
        ('seaborn', 'sns'),
        ('statsmodels', None),
        ('sklearn', None),
    ]

    success_count = 0
    failed_packages = []

    for package_name, alias in packages_to_test:
        try:
            if alias:
                exec(f"import {package_name} as {alias}")
                module = eval(alias)
            else:
                exec(f"import {package_name}")
                module = eval(package_name)

            version = getattr(module, '__version__', 'unknown')
            print(f"✅ {package_name:20} {version}")
            success_count += 1
        except ImportError as e:
            print(f"❌ {package_name:20} 未安装")
            failed_packages.append(package_name)

    print("\n" + "="*60)
    print(f"测试结果: {success_count}/{len(packages_to_test)} 个包安装成功")
    print("="*60)

    if failed_packages:
        print(f"\n需要安装的包: {', '.join(failed_packages)}")
        print("\n安装命令:")
        print(f"pip install {' '.join(failed_packages)}")
    else:
        print("\n🎉 所有依赖包安装成功！环境配置完成！")


if __name__ == "__main__":
    main()
