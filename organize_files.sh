#!/bin/bash

# 移动文档文件到 docs/
mv -f *.md docs/ 2>/dev/null

# 移动测试文件到 tests/
mv -f test_*.py tests/ 2>/dev/null

# 移动脚本文件到 scripts/
mv -f download_*.py scripts/ 2>/dev/null
mv -f check_*.py scripts/ 2>/dev/null
mv -f start.bat scripts/ 2>/dev/null

# config.py 保留在根目录（配置文件）
# requirements.txt 保留在根目录（依赖文件）
# README.md 会被移到 docs，需要移回来
if [ -f "docs/README.md" ]; then
    mv docs/README.md ./
fi

echo "文件整理完成！"
