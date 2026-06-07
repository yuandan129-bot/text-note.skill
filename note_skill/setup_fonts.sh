#!/bin/bash
# 元旦便签 Skill — 字体下载脚本
# MiSans 是小米开源字体，可免费商用
# 来源: https://github.com/MiSans/MiSans

set -e

FONT_DIR="$(cd "$(dirname "$0")" && pwd)/MiSans/ttf"
mkdir -p "$FONT_DIR"

echo "📦 下载 MiSans 字体..."
echo "   目标: $FONT_DIR"

# MiSans GitHub Release (v4.0)
MISANS_URL="https://github.com/MiSans/MiSans/raw/main/ttf"

FONTS=(
    "MiSans-Regular.ttf"
    "MiSans-Medium.ttf"
    "MiSans-Semibold.ttf"
    "MiSans-Demibold.ttf"
    "MiSans-Bold.ttf"
)

for font in "${FONTS[@]}"; do
    if [ -f "$FONT_DIR/$font" ]; then
        echo "   ✅ $font 已存在，跳过"
    else
        echo "   ⬇ $font ..."
        curl -sL "$MISANS_URL/$font" -o "$FONT_DIR/$font" || echo "   ⚠️ 下载失败，请手动下载: $MISANS_URL/$font"
    fi
done

echo ""
echo "✅ 字体准备完成"
echo ""
echo "如果没有网络，也可以手动从 https://github.com/MiSans/MiSans 下载 TTF 文件放入 $FONT_DIR"
