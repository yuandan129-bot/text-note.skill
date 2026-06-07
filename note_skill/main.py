#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
文字转图片分享 Skill — 核心渲染引擎 v2
- 结构化输入（JSON）：Claude 预处理文本 → 本脚本渲染
- 适配手机阅读的字号体系
- 语义驱动的 SVG 装饰图形
"""

import os
import sys
import json
import math
import argparse
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# ── 项目根目录 ──────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
FONTS_DIR = PROJECT_ROOT / "fonts"
OUTPUT_DIR = PROJECT_ROOT / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ── 字体搜索路径 ─────────────────────────────────────────────
MISANS_DIR = PROJECT_ROOT / "MiSans" / "ttf"
FONT_SEARCH_PATHS = [
    MISANS_DIR / "MiSans-Regular.ttf",
    "/Users/yuandan/Library/Application Support/com.electron.lark.font_workaround/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/Supplemental/Songti.ttc",
]

# 字重映射：weight → MiSans 文件名
WEIGHT_FILE_MAP = {
    "light":    MISANS_DIR / "MiSans-Light.ttf",
    "regular":  MISANS_DIR / "MiSans-Regular.ttf",
    "medium":   MISANS_DIR / "MiSans-Medium.ttf",
    "semibold": MISANS_DIR / "MiSans-Semibold.ttf",
    "demibold": MISANS_DIR / "MiSans-Demibold.ttf",
    "bold":     MISANS_DIR / "MiSans-Bold.ttf",
    "heavy":    MISANS_DIR / "MiSans-Heavy.ttf",
}

# ── 预设配置 ─────────────────────────────────────────────────
PRESETS = {
    "standard": {"width": 1080, "dpi": 144, "body_size": 30, "line_height_ratio": 1.7},
    "xhs":      {"width": 1080, "dpi": 144, "body_size": 30, "line_height_ratio": 1.7},
    "hd":       {"width": 1500, "dpi": 200, "body_size": 34, "line_height_ratio": 1.7},
}

# 页头/页尾字号统一
META_SIZE = 20
TITLE_SIZE_DELTA = 8  # 标题比正文大 8px

# ── 色板 ─────────────────────────────────────────────────────
MORANDI_COLORS = {
    "wheat":    (245, 245, 220),  # #F5F5DC
    "ice_blue": (230, 234, 240),  # #E6EAF0
    "jelly":    (200, 235, 210),  # 极浅果冻绿
}
COLOR_WHITE   = (255, 255, 255)
COLOR_TEXT    = (55, 55, 55)   # 非纯黑，降低 10% 避免"死黑"
COLOR_MUTED   = (140, 140, 140)
COLOR_SEP     = (210, 210, 210)
COLOR_ACCENT_WARM = (200, 80, 60)
COLOR_ACCENT_COOL = (60, 100, 180)

# ── 输入 JSON Schema 说明 ───────────────────────────────────
# {
#   "title": "可选标题",
#   "sections": [
#     {"type": "title",  "text": "大标题"},
#     {"type": "body",   "text": "正文段落"},
#     {"type": "bullets","items": ["分点1", "分点2"]},
#     {"type": "highlight", "text": "金句/强调"},
#     {"type": "spacer"}
#   ]
# }
# 兼容纯文本：直接传字符串，按 body 处理。


# ═══════════════════════════════════════════════════════════════
# 字体加载器
# ═══════════════════════════════════════════════════════════════

class FontManager:
    """多字重字体管理器：MiSans 优先，回退到系统 PingFang/STHeiti"""

    def __init__(self):
        self._cache = {}
        self._fallback = None  # TTC 回退路径
        self._ttc_index_map = {"regular": 0, "light": 1, "medium": 2, "bold": 3}

    def _get_font_path(self, weight="regular"):
        """优先使用 MiSans 独立 TTF，回退到系统 TTC"""
        # 尝试 MiSans 对应字重文件
        misans_path = WEIGHT_FILE_MAP.get(weight)
        if misans_path and misans_path.exists():
            return str(misans_path), False  # (path, is_ttc)

        # 回退到搜索路径
        for path in FONT_SEARCH_PATHS:
            if Path(path).exists():
                return str(path), path.suffix == ".ttc"

        raise FileNotFoundError("未找到可用字体")

    def load(self, size, weight="regular"):
        cache_key = (size, weight)
        if cache_key in self._cache:
            return self._cache[cache_key]

        font_path, is_ttc = self._get_font_path(weight)
        index = self._ttc_index_map.get(weight, 0) if is_ttc else 0

        try:
            font = ImageFont.truetype(font_path, size=size, index=index, encoding="utf-8")
        except Exception:
            font = ImageFont.truetype(font_path, size=size, index=0, encoding="utf-8")

        self._cache[cache_key] = font
        return font


font_manager = FontManager()


# ═══════════════════════════════════════════════════════════════
# 语义分析引擎（同 v1）
# ═══════════════════════════════════════════════════════════════

class SemanticAnalyzer:
    EMOTION_DICT = {
        "宁静": ["安静", "平静", "宁静", "沉淀", "慢", "停", "静", "平和", "从容", "心安",
                 "自然", "简单", "纯粹", "空白", "留白", "空间", "呼吸", "等待", "耐心"],
        "激昂": ["燃", "奔跑", "冲", "突破", "打破", "改变", "颠覆", "狂", "热烈", "激动",
                 "沸腾", "爆发", "力量", "强大", "不容", "绝不", "必须", "一定要"],
        "忧伤": ["悲伤", "难过", "泪", "孤独", "寂寞", "失去", "告别", "遗憾", "错过",
                 "无法", "回不去", "曾经", "深", "痛", "叹息", "坠落"],
        "好奇": ["为什么", "探索", "发现", "原来", "居然", "谜", "隐藏", "秘密",
                 "好奇", "观察", "注意", "有趣", "神奇", "惊讶", "原来如此"],
        "笃定": ["相信", "坚持", "一定", "确定", "信念", "原则", "底层", "真理",
                 "不变", "本质", "核心", "终局", "长期", "慢就是快", "复利", "积累"],
    }
    THEME_DICT = {
        "科技": ["代码", "算法", "AI", "编程", "系统", "架构", "网络", "数据", "软件",
                 "技术", "程序", "接口", "开源", "GitHub", "工具", "效率", "模型"],
        "哲学": ["意义", "存在", "自由", "意志", "时间", "死亡", "虚无", "真实",
                 "意识", "本质", "因果", "道德"],
        "生活": ["日常", "周末", "早上", "晚上", "吃饭", "散步", "咖啡", "书", "音乐",
                 "电影", "花", "猫", "狗", "家", "房间", "窗", "阳光", "雨"],
        "自然": ["山", "海", "森林", "树", "星辰", "星空", "月亮", "太阳", "风", "云",
                 "河", "湖", "草", "石", "花", "鸟", "鱼", "叶", "光"],
        "商业": ["创业", "产品", "用户", "市场", "增长", "收入", "融资", "公司", "策略",
                 "竞争", "壁垒", "品牌", "营销", "管理", "团队", "投资", "价值"],
        "成长": ["学习", "进步", "改变", "习惯", "自律", "反思", "复盘", "迭代", "进化",
                 "升级", "突破", "舒适区", "勇气", "失败"],
    }
    ACTION_DICT = {
        "拆解": ["拆解", "分析", "分解", "拆分", "解剖", "看清", "理清", "梳理", "细化"],
        "连接": ["连接", "关联", "链接", "结合", "融合", "综合", "桥接", "耦合"],
        "构建": ["构建", "建立", "搭建", "创造", "设计", "打造", "建造", "塑造"],
        "选择": ["选择", "决策", "取舍", "放弃", "专注", "聚焦", "断舍离", "减法", "优先"],
        "反思": ["反思", "回顾", "复盘", "审视", "质疑", "反问", "重新思考", "推敲"],
    }
    TIME_DICT = {
        "清晨": ["清晨", "黎明", "日出", "早晨", "晨曦", "朝", "晨"],
        "深夜": ["深夜", "凌晨", "夜", "夜晚", "星空", "失眠", "熬夜", "夜色"],
        "回忆": ["回忆", "记得", "小时候", "曾经", "过去", "从前", "那时", "往事", "记忆", "怀念"],
        "展望": ["未来", "将来", "明天", "终将", "即将", "前方", "愿景", "预期"],
    }

    def __init__(self, text: str):
        self.text = text
        self.chars = len(text.replace("\n", "").replace(" ", ""))

    def analyze(self) -> dict:
        return {
            "emotion":    self._score(self.EMOTION_DICT),
            "theme":      self._score(self.THEME_DICT),
            "action":     self._score(self.ACTION_DICT),
            "time":       self._score(self.TIME_DICT),
            "rhythm":     self._rhythm_analysis(),
            "char_count": self.chars,
            "reading_minutes": max(1, self.chars // 400),
        }

    def _score(self, category_dict: dict) -> dict:
        scores = {}
        for label, keywords in category_dict.items():
            scores[label] = sum(self.text.count(kw) for kw in keywords)
        best = max(scores, key=scores.get) if any(scores.values()) else list(category_dict.keys())[0]
        return {"best": best, "scores": scores, "total_hits": sum(scores.values())}

    def _rhythm_analysis(self) -> dict:
        sentences = [s.strip() for s in self.text.replace("。", "。|")
                     .replace("！", "！|").replace("？", "？|")
                     .replace("\n", "|").split("|") if s.strip()]
        if not sentences:
            sentences = [self.text]
        lengths = [len(s) for s in sentences]
        short_count = sum(1 for l in lengths if l < 15)
        long_count = sum(1 for l in lengths if l > 50)
        if short_count > len(lengths) * 0.6:
            rt = "短句连击"
        elif long_count > len(lengths) * 0.5:
            rt = "长句铺陈"
        else:
            rt = "问答交替"
        return {"type": rt, "avg_length": round(sum(lengths)/len(lengths), 1),
                "sentence_count": len(sentences)}

    def is_short_text(self) -> bool:
        return self.chars < 100


# ═══════════════════════════════════════════════════════════════
# SVG 装饰图形生成器（同 v1，20 种语义母题）
# ═══════════════════════════════════════════════════════════════

class SVGDecorator:
    def __init__(self, analysis: dict):
        self.a = analysis
        self.emotion = analysis["emotion"]["best"]
        self.theme = analysis["theme"]["best"]
        self.action = analysis["action"]["best"]
        self.time_sense = analysis["time"]["best"]
        self.rhythm = analysis["rhythm"]["type"]

    def get_decor_color(self):
        if self.emotion in ("激昂", "笃定"):
            return COLOR_ACCENT_WARM
        elif self.emotion in ("宁静", "忧伤", "好奇"):
            return COLOR_ACCENT_COOL
        return COLOR_MUTED

    def get_primary_motif(self):
        dims = [
            ("emotion", sum(self.a["emotion"]["scores"].values())),
            ("theme", sum(self.a["theme"]["scores"].values())),
            ("action", sum(self.a["action"]["scores"].values())),
            ("time", sum(self.a["time"]["scores"].values())),
        ]
        dims.sort(key=lambda x: x[1], reverse=True)
        return dims[0][0] if dims[0][1] > 0 else "emotion"

    def generate(self, box_size=50):
        primary = self.get_primary_motif()
        color = self.get_decor_color()
        paths = []

        if primary == "emotion":
            if self.emotion == "宁静":
                paths.append(self._svg_wave(box_size, box_size))
                paths.append(self._svg_semicircle(box_size, box_size))
            elif self.emotion == "激昂":
                paths.append(self._svg_radial(box_size, box_size))
            elif self.emotion == "忧伤":
                paths.append(self._svg_raindrops(box_size, box_size))
            elif self.emotion == "好奇":
                paths.append(self._svg_spiral(box_size, box_size))
            else:
                paths.append(self._svg_concentric(box_size, box_size))
        elif primary == "theme":
            motif_map = {
                "科技": self._svg_circuit, "哲学": self._svg_mobius,
                "生活": self._svg_teacup, "自然": self._svg_branch,
                "商业": self._svg_gear, "成长": self._svg_stairs,
            }
            fn = motif_map.get(self.theme, self._svg_circuit)
            paths.append(fn(box_size, box_size))
        elif primary == "action":
            motif_map = {
                "拆解": self._svg_deconstruct, "连接": self._svg_connect,
                "构建": self._svg_build, "选择": self._svg_fork,
                "反思": self._svg_mirror,
            }
            fn = motif_map.get(self.action, self._svg_mirror)
            paths.append(fn(box_size, box_size))
        elif primary == "time":
            motif_map = {
                "清晨": self._svg_sunrise, "深夜": self._svg_crescent,
                "回忆": self._svg_dots, "展望": self._svg_horizon,
            }
            fn = motif_map.get(self.time_sense, self._svg_sunrise)
            paths.append(fn(box_size, box_size))
        else:
            if self.rhythm == "短句连击":
                paths.append(self._svg_dots_scatter(box_size, box_size))
            elif self.rhythm == "长句铺陈":
                paths.append(self._svg_flow(box_size, box_size))
            else:
                paths.append(self._svg_symmetry(box_size, box_size))

        return [(p, color) for p in paths]

    # ── SVG 路径生成 ──
    def _svg_wave(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-25},{cy} Q {cx-12},{cy-10} {cx},{cy} Q {cx+12},{cy+10} {cx+25},{cy}'
    def _svg_semicircle(self, w, h):
        cx, cy, r = w/2, h/2, 20
        return f'M {cx-r},{cy} A {r},{r} 0 0,1 {cx+r},{cy}'
    def _svg_radial(self, w, h):
        cx, cy = w/2, h/2
        return ' '.join(f'M {cx},{cy} L {cx+30*math.sin(math.radians(a)):.0f},{cy-30*math.cos(math.radians(a)):.0f}' for a in [-25,0,25])
    def _svg_raindrops(self, w, h):
        cx, cy = w/2, h/2
        return ' '.join(f'M {cx+dx:.0f},{cy-14} L {cx+dx:.0f},{cy+4}' for dx in [-10,0,10])
    def _svg_spiral(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx},{cy} C {cx+4},{cy-12} {cx+20},{cy-8} {cx+16},{cy+4} C {cx+12},{cy+16} {cx-8},{cy+14} {cx-12},{cy+4} C {cx-16},{cy-6} {cx-6},{cy-12} {cx},{cy-10}'
    def _svg_concentric(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-10},{cy} A 10,10 0 1,1 {cx+10},{cy} A 10,10 0 1,1 {cx-10},{cy} M {cx-18},{cy} A 18,18 0 1,1 {cx+18},{cy} A 18,18 0 1,1 {cx-18},{cy}'
    def _svg_circuit(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-22},{cy-12} L {cx-4},{cy-12} L {cx-4},{cy+4} L {cx+8},{cy+4} L {cx+8},{cy-8} L {cx+22},{cy-8}'
    def _svg_mobius(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-16},{cy} C {cx-16},{cy-12} {cx+16},{cy-12} {cx+16},{cy} C {cx+16},{cy+12} {cx-16},{cy+12} {cx-16},{cy}'
    def _svg_teacup(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-8},{cy+8} L {cx-8},{cy-12} C {cx-8},{cy-18} {cx+8},{cy-18} {cx+8},{cy-12} L {cx+8},{cy+8} M {cx+8},{cy-8} C {cx+14},{cy-10} {cx+12},{cy-14} {cx+10},{cy-16}'
    def _svg_branch(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx},{cy+16} Q {cx-4},{cy} {cx-12},{cy-4} M {cx},{cy+16} Q {cx+4},{cy} {cx+8},{cy-12} M {cx},{cy+4} Q {cx-8},{cy-4} {cx-16},{cy-4}'
    def _svg_gear(self, w, h):
        cx, cy, r = w/2, h/2, 16
        return ' '.join(f'M {cx+(r-4)*math.cos(math.radians(i*45)):.0f},{cy+(r-4)*math.sin(math.radians(i*45)):.0f} L {cx+r*math.cos(math.radians(i*45)):.0f},{cy+r*math.sin(math.radians(i*45)):.0f}' for i in range(8))
    def _svg_stairs(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-18},{cy+8} L {cx-8},{cy+8} L {cx-8},{cy} L {cx},{cy} L {cx},{cy-8} L {cx+8},{cy-8} L {cx+8},{cy-16}'
    def _svg_deconstruct(self, w, h):
        cx, cy = w/2, h/2
        rects = [f'M {cx+dx-10:.0f},{cy+dy-7:.0f} h {20} v {14} h {-20} Z' for dx, dy in [(-8,-8),(0,0),(8,8)]]
        return ' '.join(rects)
    def _svg_connect(self, w, h):
        cx, cy = w/2, h/2
        return ' '.join(f'M {cx+18*math.cos(math.radians(a)):.0f},{cy+18*math.sin(math.radians(a)):.0f} L {cx:.0f},{cy:.0f}' for a in [0,72,144,216,288]) + f' M {cx-5},{cy} A 5,5 0 1,1 {cx+5},{cy} A 5,5 0 1,1 {cx-5},{cy}'
    def _svg_build(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-12},{cy+10} L {cx-12},{cy-8} M {cx+12},{cy+10} L {cx+12},{cy-8} M {cx-16},{cy-8} L {cx+16},{cy-8}'
    def _svg_fork(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx},{cy+12} L {cx},{cy-4} L {cx-14},{cy-14} M {cx},{cy-4} L {cx+14},{cy-14}'
    def _svg_mirror(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-16},{cy-8} Q {cx},{cy-16} {cx+16},{cy-8} M {cx-16},{cy+8} Q {cx},{cy+16} {cx+16},{cy+8}'
    def _svg_sunrise(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-16},{cy+4} A 16,16 0 0,1 {cx+16},{cy+4} M {cx-20},{cy+4} L {cx+20},{cy+4}'
    def _svg_crescent(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-12},{cy-8} A 12,12 0 1,1 {cx+4},{cy+8} A 8,8 0 1,0 {cx-12},{cy-8}'
    def _svg_dots(self, w, h):
        cx, cy = w/2, h/2
        import random; rng = random.Random(42)
        return ' '.join(f'M {cx+rng.uniform(-20,20):.0f},{cy+rng.uniform(-20,20):.0f} A 1.5,1.5 0 1,1 {cx+rng.uniform(-20,20):.0f},{cy+rng.uniform(-20,20):.0f}' for _ in range(10))
    def _svg_horizon(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-22},{cy+6} L {cx+22},{cy+6} M {cx},{cy+6} L {cx},{cy-18}'
    def _svg_dots_scatter(self, w, h):
        cx, cy = w/2, h/2
        return ' '.join(f'M {cx+dx:.0f},{cy+dy-2:.0f} A 2,2 0 1,1 {cx+dx:.0f},{cy+dy-1:.0f}' for dx,dy in [(-18,-8),(-4,12),(10,-14),(20,4),(-12,4),(14,-4)])
    def _svg_flow(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-20},{cy} C {cx-12},{cy-12} {cx+8},{cy+12} {cx+20},{cy}'
    def _svg_symmetry(self, w, h):
        cx, cy = w/2, h/2
        return f'M {cx-14},{cy-10} L {cx},{cy} L {cx-14},{cy+10} M {cx+14},{cy-10} L {cx},{cy} L {cx+14},{cy+10}'


# ═══════════════════════════════════════════════════════════════
# 天气图标 (SVG Path 字典)
# ═══════════════════════════════════════════════════════════════

WEATHER_ICONS = {
    "晴": [
        (f'M 16,16 m -8,0 a 8,8 0 1,1 16,0 a 8,8 0 1,1 -16,0', "fill"),
        (f'M 16,4 L 16,1 M 16,28 L 16,31 M 4,16 L 1,16 M 31,16 L 28,16 '
         f'M 7.5,7.5 L 5.4,5.4 M 26.6,26.6 L 24.5,24.5 '
         f'M 24.5,7.5 L 26.6,5.4 M 7.5,24.5 L 5.4,26.6', "stroke"),
    ],
    "多云": [
        (f'M 12,20 A 6,6 0 0,1 20,17 A 5,5 0 0,1 26,15 '
         f'A 7,7 0 0,1 20,25 L 12,25 A 5,5 0 0,1 12,20', "fill"),
    ],
    "阴": [
        (f'M 8,22 A 5,5 0 0,1 8,26 L 24,26 A 5,5 0 0,1 24,22 '
         f'M 10,20 A 6,6 0 0,1 18,16 A 8,8 0 0,1 28,16 L 30,22', "stroke"),
    ],
    "雨": [
        (f'M 6,16 A 6,6 0 0,1 14,12 A 8,8 0 0,1 24,12 L 28,16', "stroke"),
        (f'M 10,18 L 8,24 M 14,18 L 12,28 M 18,18 L 16,26 M 22,18 L 20,28', "stroke"),
    ],
    "雪": [
        (f'M 6,16 A 6,6 0 0,1 14,12 A 8,8 0 0,1 24,12 L 28,16', "stroke"),
        (f'M 10,20 A 1.5,1.5 0 1,1 10,20.1 '
         f'M 16,22 A 1.5,1.5 0 1,1 16,22.1 M 13,26 A 1.5,1.5 0 1,1 13,26.1 '
         f'M 20,20 A 1.5,1.5 0 1,1 20,20.1 M 22,27 A 1.5,1.5 0 1,1 22,27.1 '
         f'M 8,26 A 1.5,1.5 0 1,1 8,26.1', "fill"),
    ],
    "雾": [
        (f'M 6,14 L 26,14 M 8,18 L 24,18 M 6,22 L 26,22 M 10,26 L 22,26', "stroke"),
    ],
}


# ═══════════════════════════════════════════════════════════════
# SVG 路径渲染辅助
# ═══════════════════════════════════════════════════════════════

def _scale_svg_path(path_str, ox, oy, scale):
    import re
    def repl(m):
        return f"{float(m.group())*scale:.1f}"
    return re.sub(r'(?<![\d.])\d+\.?\d*', repl, path_str)


def _draw_svg_path(draw, path_str, fill=None, outline=None, width=1):
    """简化版 SVG path 渲染器"""
    commands = path_str.replace(',', ' ').split()
    i = 0
    current = (0, 0)
    while i < len(commands):
        cmd = commands[i]
        if cmd == 'M':
            current = (float(commands[i+1]), float(commands[i+2])); i += 3
        elif cmd == 'L':
            x, y = float(commands[i+1]), float(commands[i+2])
            draw.line([current, (x, y)], fill=outline or fill, width=width)
            current = (x, y); i += 3
        elif cmd == 'Q':
            cx, cy = float(commands[i+1]), float(commands[i+2])
            ex, ey = float(commands[i+3]), float(commands[i+4])
            _draw_bezier(draw, current, (cx, cy), (ex, ey), fill=outline or fill, width=width, order=2)
            current = (ex, ey); i += 5
        elif cmd == 'C':
            c1 = (float(commands[i+1]), float(commands[i+2]))
            c2 = (float(commands[i+3]), float(commands[i+4]))
            ex, ey = float(commands[i+5]), float(commands[i+6])
            _draw_bezier(draw, current, c1, c2, (ex, ey), fill=outline or fill, width=width, order=3)
            current = (ex, ey); i += 7
        elif cmd == 'A':
            rx, ry = float(commands[i+1]), float(commands[i+2])
            ex, ey = float(commands[i+6]), float(commands[i+7])
            if fill:
                draw.ellipse([ex-rx, ey-ry, ex+rx, ey+ry], fill=fill)
            else:
                draw.ellipse([ex-rx, ey-ry, ex+rx, ey+ry], outline=outline, width=width)
            current = (ex, ey); i += 8
        elif cmd == 'Z':
            i += 1
        else:
            i += 1


def _draw_bezier(draw, start, *controls, fill=None, width=1, order=2):
    steps = 20
    points = [start]
    for t_idx in range(1, steps+1):
        t = t_idx / steps
        if order == 2:
            x = (1-t)**2*start[0] + 2*(1-t)*t*controls[0][0] + t**2*controls[1][0]
            y = (1-t)**2*start[1] + 2*(1-t)*t*controls[0][1] + t**2*controls[1][1]
        else:
            x = (1-t)**3*start[0]+3*(1-t)**2*t*controls[0][0]+3*(1-t)*t**2*controls[1][0]+t**3*controls[2][0]
            y = (1-t)**3*start[1]+3*(1-t)**2*t*controls[0][1]+3*(1-t)*t**2*controls[1][1]+t**3*controls[2][1]
        points.append((x, y))
    draw.line(points, fill=fill, width=width)


def draw_weather_icon(draw, weather_text, x, y, size=28):
    """在指定位置绘制天气图标"""
    icon_data = WEATHER_ICONS.get(weather_text, WEATHER_ICONS["晴"])
    scale = size / 32.0
    for path_str, mode in icon_data:
        scaled = _scale_svg_path(path_str, x, y, scale)
        if mode == "fill":
            _draw_svg_path(draw, scaled, fill=COLOR_MUTED)
        else:
            _draw_svg_path(draw, scaled, outline=COLOR_MUTED, width=1)


# ═══════════════════════════════════════════════════════════════
# 排版引擎
# ═══════════════════════════════════════════════════════════════

class LayoutEngine:
    def __init__(self, preset: dict):
        self.width = preset["width"]
        self.dpi = preset["dpi"]
        self.body_size = preset["body_size"]
        self.line_height_ratio = preset["line_height_ratio"]

        self.padding = int(self.width * 0.10)
        self.content_width = self.width - 2 * self.padding
        self.line_height = int(self.body_size * self.line_height_ratio)
        self.para_spacing = int(self.line_height * 0.8)

        # ── 字重层次体系（MiSans 多字重）──
        # L1: 页头/页尾 → Regular + 小号
        # L2: 正文      → Regular
        # L3: 分点关键词 → Medium
        # L4: 强调/金句  → DemiBold + 稍大
        # L5: 标题      → Bold + 最大

        # 页头页尾（统一字号 META_SIZE = 20）
        self.header_height = 132
        self.meta_font = font_manager.load(META_SIZE, "regular")

        # 标题（L5）
        self.title_size = self.body_size + TITLE_SIZE_DELTA
        self.title_font = font_manager.load(self.title_size, "bold")
        self.title_line_height = int(self.title_size * 1.35)

        # 正文（L2）
        self.body_font = font_manager.load(self.body_size, "regular")

        # 强调/金句（L4）
        self.highlight_size = self.body_size + 4
        self.highlight_font = font_manager.load(self.highlight_size, "demibold")
        self.highlight_line_height = int(self.highlight_size * 1.55)

        # 分点（L2 + L3 混合）
        self.bullet_size = self.body_size
        self.bullet_font = font_manager.load(self.bullet_size, "regular")
        self.bullet_em_font = font_manager.load(self.bullet_size, "medium")

        # 页尾（紧凑，紧贴正文末尾）
        self.footer_height = 50
        self.footer_font = font_manager.load(META_SIZE, "regular")

    def wrap_text(self, text, draw, font=None):
        """按内容宽度断行，含孤字控制(≤2字合并)和避头标点"""
        if font is None:
            font = self.body_font
        lines = []
        current = ""
        for char in text:
            test = current + char
            bbox = draw.textbbox((0, 0), test, font=font)
            if bbox[2] - bbox[0] > self.content_width:
                if current:
                    lines.append(current)
                current = char
            else:
                current = test
        if current:
            lines.append(current)

        # ── 孤字控制：末行 ≤2 字 → 合并到前行 ──
        if len(lines) >= 2:
            last = lines[-1]
            while len(last) <= 2 and len(lines) >= 2:
                prev = lines[-2]
                if len(prev) <= 2:
                    break  # 前行也太短，不合并
                # 从前行移 1 字到末行
                moved = prev[-1]
                lines[-2] = prev[:-1]
                lines[-1] = moved + last
                last = lines[-1]
                # 检查前行宽度
                bbox = draw.textbbox((0, 0), lines[-2], font=font)
                if bbox[2] - bbox[0] > self.content_width:
                    # 放不下，再移一字
                    if len(lines[-2]) >= 3:
                        moved2 = lines[-2][-1]
                        lines[-2] = lines[-2][:-1]
                        lines[-1] = moved2 + lines[-1]
                        last = lines[-1]
                    else:
                        # 恢复
                        lines[-1] = last[len(moved):]
                        lines[-2] = prev
                        break

        # ── 避头标点 ──
        HEAD_PUNCT = set("，。！？、》」』）】,.;:!?)")
        for i in range(1, len(lines)):
            while lines[i] and lines[i][0] in HEAD_PUNCT:
                lines[i-1] = lines[i-1] + lines[i][0]
                lines[i] = lines[i][1:]

        return lines

    def draw_justified_line(self, draw, text, y, font, max_w, x_start, fill):
        """绘制两端对齐的单行文字：字符间均分剩余空间"""
        if not text:
            return
        bbox = draw.textbbox((0, 0), text, font=font)
        text_w = bbox[2] - bbox[0]
        if text_w >= max_w or len(text) <= 1:
            # 不需要拉伸或只有一个字：左对齐
            draw.text((x_start, y), text, font=font, fill=fill)
            return

        extra = max_w - text_w
        gap = extra / (len(text) - 1)  # 字间均分

        cx = x_start
        for i, char in enumerate(text):
            draw.text((cx, y), char, font=font, fill=fill)
            cw = draw.textbbox((0, 0), char, font=font)[2]
            cx += cw + gap


# ═══════════════════════════════════════════════════════════════
# 结构化渲染器
# ═══════════════════════════════════════════════════════════════

class NoteRenderer:
    def __init__(self, preset_name="standard"):
        self.preset = PRESETS[preset_name]
        self.preset_name = preset_name
        self.width = self.preset["width"]

    def render(self, content, weather="晴") -> str:
        """
        主渲染流程。
        content: str (纯文本兼容) 或 dict (结构化 JSON)
        """
        # 解析输入
        if isinstance(content, str):
            sections = self._plain_to_sections(content)
        else:
            sections = content.get("sections", [])
            if content.get("title"):
                sections.insert(0, {"type": "title", "text": content["title"]})

        # 拼合全文用于语义分析
        full_text = self._extract_full_text(sections)
        analyzer = SemanticAnalyzer(full_text)
        analysis = analyzer.analyze()

        # 排版引擎
        layout = LayoutEngine(self.preset)

        # 预计算总高度：先在虚拟 draw 上量所有 section
        temp_img = Image.new("RGBA", (self.width, 100), (255, 255, 255, 255))
        temp_draw = ImageDraw.Draw(temp_img)
        section_heights = self._measure_sections(sections, layout, temp_draw)
        body_height = sum(section_heights)

        footer_gap = 54  # 正文结束到页尾分隔线的固定间距
        total_height = int(layout.padding + layout.header_height +
                           body_height + footer_gap + layout.footer_height)

        # 短文本控制
        if analyzer.is_short_text():
            total_height = min(total_height, 1920)

        # 创建画布（先给足高度，后面裁剪）
        img = Image.new("RGBA", (self.width, total_height + 500), (255, 255, 255, 255))
        draw = ImageDraw.Draw(img)

        # 绘制各层
        y = self._draw_header(draw, layout, analysis, weather, analyzer.is_short_text())
        y = self._draw_sections(draw, layout, sections, y, img)

        # 页尾：抵消最后一段的 para_spacing，加入 54px 间距
        footer_y = y - layout.para_spacing + 54
        self._draw_footer_at(draw, layout, footer_y, img)

        # 实际高度：页尾内容 + 底部留白 24px
        actual_height = footer_y + 68
        img = img.crop((0, 0, self.width, actual_height))

        # 输出：仅 JPG，文件名 = 主题_月日
        now = datetime.now()
        date_str = f"{now.month}月{now.day}日"

        # 从内容中提取标题作为文件名前缀
        title = ""
        if isinstance(content, dict):
            title = content.get("title", "")
        if title:
            # 截取标题前 12 个字，去掉标点
            import re
            short = re.sub(r'[？?！!。，,、\s]', '', title)[:12]
            filename = f"{short}_{date_str}.jpg"
        else:
            filename = f"便签_{date_str}.jpg"

        jpg_path = OUTPUT_DIR / filename

        # RGB 转换
        h = img.size[1]
        img_rgb = Image.new("RGB", (self.width, h), (255, 255, 255))
        img_rgb.paste(img, mask=img.split()[3])
        img_rgb.save(str(jpg_path), "JPEG", quality=95, dpi=(layout.dpi, layout.dpi))

        if jpg_path.stat().st_size == 0:
            raise RuntimeError(f"输出文件为空: {jpg_path}")

        return str(jpg_path), analysis

    # ── 纯文本兼容 ─────────────────────────────────────────
    def _plain_to_sections(self, text):
        """将纯文本按段落拆分为 body sections"""
        sections = []
        for para in text.strip().split('\n'):
            para = para.strip()
            if para:
                sections.append({"type": "body", "text": para})
            else:
                sections.append({"type": "spacer"})
        return sections

    def _extract_full_text(self, sections):
        texts = []
        for s in sections:
            if s["type"] == "bullets":
                texts.extend(s.get("items", []))
            elif s["type"] in ("body", "title", "highlight"):
                texts.append(s.get("text", ""))
        return ' '.join(texts)

    # ── 高度预计算 ─────────────────────────────────────────
    def _measure_sections(self, sections, layout, draw):
        heights = []
        for s in sections:
            t = s["type"]
            if t == "title":
                lines = layout.wrap_text(s["text"], draw, layout.title_font)
                heights.append(len(lines) * layout.title_line_height + 16)
            elif t == "body":
                lines = layout.wrap_text(s["text"], draw, layout.body_font)
                heights.append(len(lines) * layout.line_height + layout.para_spacing)
            elif t == "bullets":
                item_h = 0
                for item in s.get("items", []):
                    lines = layout.wrap_text(item, draw, layout.bullet_font)
                    item_h += len(lines) * layout.line_height + 12
                heights.append(item_h + 8)
            elif t == "highlight":
                lines = layout.wrap_text(s["text"], draw, layout.highlight_font)
                heights.append(len(lines) * layout.highlight_line_height + 32)
            elif t == "illustration":
                img_h = int(layout.content_width * 3 / 8)
                cap = s.get("concept", "")
                cap_lines = len(layout.wrap_text(cap, draw, layout.footer_font)) if cap else 0
                heights.append(img_h + cap_lines * 18 + 28)
            elif t == "table":
                # 快速估算：按最长单元格估算行高
                headers = s.get("headers", [])
                rows = s.get("rows", [])
                all_rows = ([headers] if headers else []) + rows
                col_count = len(headers) or (len(rows[0]) if rows else 1)
                cw = layout.content_width
                # 粗略列宽
                col_w = cw // max(col_count, 1)
                table_font = font_manager.load(layout.body_size - 2, "regular")
                lh = int((layout.body_size - 2) * 1.5)
                cell_pad = 24
                total_h = 0
                for row in all_rows:
                    max_lines = 1
                    for cell in row:
                        est_lines = max(1, len(str(cell)) * (layout.body_size - 2) // (col_w - cell_pad) + 1)
                        max_lines = max(max_lines, est_lines)
                    total_h += max_lines * lh + 16
                total_h += 12  # 边框
                heights.append(total_h + layout.para_spacing)
            elif t == "spacer":
                heights.append(layout.para_spacing)
        return heights

    # ── 页头绘制 ─────────────────────────────────────────
    def _draw_header(self, draw, layout, analysis, weather, is_short):
        pad = layout.padding
        info_y = pad + 24

        # 左侧：阅读时长
        mins = analysis["reading_minutes"]
        reading_text = f"阅读时长约 {mins}min"
        draw.text((pad, info_y), reading_text,
                  font=layout.meta_font, fill=COLOR_MUTED)

        # 右侧：生成日期
        today = datetime.now().strftime("%Y.%-m.%-d")
        date_text = today
        date_bbox = draw.textbbox((0, 0), date_text, font=layout.meta_font)
        date_w = date_bbox[2] - date_bbox[0]
        draw.text((self.width - pad - date_w, info_y), date_text,
                  font=layout.meta_font, fill=COLOR_MUTED)

        # 文字与线条之间留白
        line_y = info_y + 42
        draw.line([(pad, line_y), (self.width - pad, line_y)],
                  fill=COLOR_SEP, width=1)

        # 线条与内容之间留白
        return line_y + 60

    # ── 内容区绘制 ─────────────────────────────────────────
    def _draw_sections(self, draw, layout, sections, start_y, img=None):
        y = start_y
        pad = layout.padding

        for s in sections:
            t = s["type"]

            if t == "title":
                y = self._draw_title(draw, layout, s["text"], y)
            elif t == "body":
                y = self._draw_body(draw, layout, s["text"], y)
            elif t == "bullets":
                y = self._draw_bullets(draw, layout, s.get("items", []), y)
            elif t == "highlight":
                y = self._draw_highlight(draw, layout, s["text"], y)
            elif t == "illustration":
                y = self._draw_illustration(draw, layout, s, y, img)
            elif t == "table":
                y = self._draw_table(draw, layout, s, y)
            elif t == "spacer":
                y += layout.para_spacing

        return y

    def _draw_title(self, draw, layout, text, y):
        """大标题：居中加粗"""
        lines = layout.wrap_text(text, draw, layout.title_font)
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=layout.title_font)
            tw = bbox[2] - bbox[0]
            x = (self.width - tw) / 2
            draw.text((x, y), line, font=layout.title_font, fill=COLOR_TEXT)
            y += layout.title_line_height
        return y + 16

    def _draw_body(self, draw, layout, text, y):
        """正文段落：两端对齐（末行左对齐）"""
        pad = layout.padding
        cw = layout.content_width
        lines = layout.wrap_text(text, draw, layout.body_font)
        last_idx = len(lines) - 1
        for i, line in enumerate(lines):
            if i == last_idx:
                # 末行左对齐
                draw.text((pad, y), line, font=layout.body_font, fill=COLOR_TEXT)
            else:
                layout.draw_justified_line(draw, line, y, layout.body_font,
                                          cw, pad, COLOR_TEXT)
            y += layout.line_height
        return y + layout.para_spacing

    def _draw_bullets(self, draw, layout, items, y):
        """分点列表：圆点 + 两端对齐文字"""
        pad = layout.padding
        bullet_char = "·"
        bullet_gap = 18
        bullet_w = draw.textbbox((0, 0), bullet_char, font=layout.bullet_font)[2]
        text_start = pad + bullet_gap
        text_max_w = layout.content_width - bullet_gap

        for item in items:
            lines = layout.wrap_text(item, draw, layout.bullet_font)
            last_idx = len(lines) - 1
            for li, line in enumerate(lines):
                if li == 0:
                    draw.text((pad, y), bullet_char,
                              font=layout.bullet_font, fill=COLOR_ACCENT_COOL)
                if li == last_idx:
                    draw.text((text_start, y), line,
                              font=layout.bullet_font, fill=COLOR_TEXT)
                else:
                    layout.draw_justified_line(draw, line, y, layout.bullet_font,
                                              text_max_w, text_start, COLOR_TEXT)
                y += layout.line_height
            y += 12
        return y

    def _draw_highlight(self, draw, layout, text, y):
        """金句/强调：加粗加大 + 两端对齐"""
        pad = layout.padding
        cw = layout.content_width
        lines = layout.wrap_text(text, draw, layout.highlight_font)
        last_idx = len(lines) - 1
        for i, line in enumerate(lines):
            if i == last_idx and len(lines) > 1:
                draw.text((pad, y), line, font=layout.highlight_font, fill=COLOR_TEXT)
            elif len(lines) == 1:
                # 单行金句左对齐
                draw.text((pad, y), line,
                         font=layout.highlight_font, fill=COLOR_TEXT)
            else:
                layout.draw_justified_line(draw, line, y, layout.highlight_font,
                                          cw, pad, COLOR_TEXT)
            y += layout.highlight_line_height
        return y + 16

    # ── 插图绘制 ─────────────────────────────────────────
    def _draw_illustration(self, draw, layout, s, y, img=None):
        """插图：嵌入图片（无边框）或渲染空占位"""
        pad = layout.padding
        cw = layout.content_width
        ill_h = int(cw * 3 / 8)   # 8:3 扁宽比例
        ill_w = cw

        image_file = s.get("image_file", "")
        concept = s.get("concept", "")

        # 尝试加载图片
        image_loaded = False
        if image_file and Path(image_file).exists():
            try:
                ill_img = Image.open(image_file).convert("RGBA")
                ill_img = ill_img.resize((ill_w, ill_h), Image.LANCZOS)
                if img is not None:
                    # 直接粘贴，不加边框不加文字
                    img.paste(ill_img, (pad, y), ill_img)
                    image_loaded = True
            except Exception:
                pass

        if not image_loaded:
            # 无图时只留空白，不画框不写文字
            pass

        y += ill_h

        # 插图下方概念标注（小字、居中、浅色）
        if concept:
            cap_font = font_manager.load(layout.body_size - 6, "regular")
            cap_lines = layout.wrap_text(concept, draw, cap_font)
            cap_lh = int((layout.body_size - 6) * 1.3)
            y += 8
            for line in cap_lines:
                bbox = draw.textbbox((0, 0), line, font=cap_font)
                tw = bbox[2] - bbox[0]
                draw.text((pad + (ill_w - tw) / 2, y), line,
                         font=cap_font, fill=COLOR_MUTED)
                y += cap_lh

        y += 20
        return y

    # ── 表格绘制 ─────────────────────────────────────────
    def _draw_table(self, draw, layout, s, y):
        """自适应表格：列宽按内容比例分配 + 换行 + 完整边框"""
        pad = layout.padding
        cw = layout.content_width
        headers = s.get("headers", [])
        rows = s.get("rows", [])
        col_count = len(headers) or (len(rows[0]) if rows else 1)

        table_font = font_manager.load(layout.body_size - 2, "regular")
        header_font = font_manager.load(layout.body_size - 2, "medium")
        lh = int((layout.body_size - 2) * 1.5)
        cell_pad_x = 12
        cell_pad_y = 8

        # ── 自动列宽：根据每列最长内容按比例分配 ──
        all_rows = ([headers] if headers else []) + rows
        col_max_chars = [0] * col_count
        for row in all_rows:
            for ci in range(min(col_count, len(row))):
                col_max_chars[ci] = max(col_max_chars[ci], len(str(row[ci])))

        # 按字符数比例分配宽度（保证最小宽度）
        total_chars = sum(col_max_chars) or 1
        col_widths = []
        for mc in col_max_chars:
            # 至少占总宽 15%，至多按比例
            ratio = max(0.15, mc / total_chars)
            col_widths.append(int(cw * ratio))

        # 归一化使总宽 = cw
        scale = cw / sum(col_widths)
        col_widths = [int(w * scale) for w in col_widths]

        # ── 预计算每行高度 ──
        def measure_row(cells):
            max_lines = 1
            for ci, cell in enumerate(cells):
                cell_w = col_widths[ci] - cell_pad_x * 2
                # 临时测量文本需要的行数
                lines = []
                current = ""
                for char in str(cell):
                    test = current + char
                    bbox = draw.textbbox((0, 0), test, font=table_font)
                    if bbox[2] - bbox[0] > cell_w:
                        if current:
                            lines.append(current)
                        current = char
                    else:
                        current = test
                if current:
                    lines.append(current)
                max_lines = max(max_lines, len(lines) or 1)
            return max_lines

        # ── 逐行绘制 ──
        x_positions = [pad]
        for w in col_widths[:-1]:
            x_positions.append(x_positions[-1] + w)

        def draw_row(cells, font, is_header=False):
            nonlocal y
            n_lines = measure_row(cells)
            row_h = n_lines * lh + cell_pad_y * 2

            # 表头浅底
            if is_header:
                draw.rectangle([pad, y, pad + cw, y + row_h],
                              fill=(248, 248, 248))

            # 每格文字
            for ci in range(col_count):
                cx = x_positions[ci] + cell_pad_x
                cy = y + cell_pad_y
                cell_w = col_widths[ci] - cell_pad_x * 2

                # 手动换行适配列宽
                cell_text = str(cells[ci]) if ci < len(cells) else ""
                lines = []
                current = ""
                for char in cell_text:
                    test = current + char
                    bbox = draw.textbbox((0, 0), test, font=font)
                    if bbox[2] - bbox[0] > cell_w:
                        if current:
                            lines.append(current)
                        current = char
                    else:
                        current = test
                if current:
                    lines.append(current)

                for line in lines:
                    draw.text((cx, cy), line, font=font, fill=COLOR_TEXT)
                    cy += lh

            y += row_h

        # ── 画表格外框 ──
        table_bottom = y  # will be updated after drawing all rows
        start_y = y

        if headers:
            draw_row(headers, header_font, is_header=True)
        for row in rows:
            draw_row(row, table_font)

        table_bottom = y

        # 画完整边框（细线）
        draw.rectangle([pad, start_y, pad + cw, table_bottom],
                      outline=COLOR_SEP, width=1)

        # 列分隔线
        for xp in x_positions[1:]:
            draw.line([(xp, start_y), (xp, table_bottom)],
                     fill=COLOR_SEP, width=1)

        y += layout.para_spacing
        return y

    # ── 页尾绘制（紧跟正文）─────────────────────────────
    def _draw_footer_at(self, draw, layout, footer_y, img=None):
        """在指定 y 位置绘制页尾：分隔线 + 头像 + 文字"""
        pad = layout.padding

        # 细分割线
        draw.line([(pad, footer_y), (self.width - pad, footer_y)],
                  fill=COLOR_SEP, width=1)

        # ── 左侧：品牌头像 + 文字（水平居中）──
        avatar_size = 24
        avatar_x = pad
        avatar_y = footer_y + 18

        # 头像：使用 PNG 素材
        avatar_path = PROJECT_ROOT / "头像.png"
        if avatar_path.exists() and img is not None:
            try:
                avatar_img = Image.open(avatar_path).convert("RGBA")
                avatar_img = avatar_img.resize((avatar_size, avatar_size), Image.LANCZOS)
                paste_x = int(avatar_x)
                paste_y = int(avatar_y)
                img.paste(avatar_img, (paste_x, paste_y), avatar_img)
            except Exception:
                _draw_brand_avatar(draw, avatar_x, avatar_y, avatar_size)
        else:
            _draw_brand_avatar(draw, avatar_x, avatar_y, avatar_size)

        # 文字：头像右侧，垂直居中
        brand_text = "由元旦的便签 Skill 制作"
        text_x = avatar_x + avatar_size + 12
        text_bbox = draw.textbbox((0, 0), brand_text, font=layout.footer_font)
        text_h = text_bbox[3] - text_bbox[1]
        text_y = avatar_y + (avatar_size - text_h) / 2 - 2
        draw.text((text_x, text_y), brand_text,
                  font=layout.footer_font, fill=COLOR_MUTED)


# ═══════════════════════════════════════════════════════════════
# 品牌头像（回退方案：Pillow 原生绘制）
# ═══════════════════════════════════════════════════════════════

def _draw_brand_avatar(draw, x, y, size):
    """双圆环 + 中心点"""
    cx, cy = x + size/2, y + size/2
    draw.ellipse([cx-size/2, cy-size/2, cx+size/2, cy+size/2],
                 outline=COLOR_MUTED, width=1)
    inner = size * 0.55
    draw.ellipse([cx-inner/2, cy-inner/2, cx+inner/2, cy+inner/2],
                 outline=COLOR_MUTED, width=1)
    dot = 3
    draw.ellipse([cx-dot, cy-dot, cx+dot, cy+dot], fill=COLOR_MUTED)


# ═══════════════════════════════════════════════════════════════
# CLI 入口
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="文字转图片分享 Skill v2 — 支持结构化输入",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 纯文本（兼容旧版）
  python3 main.py "你的文本内容"

  # 结构化 JSON（通过文件）
  python3 main.py -f structured_input.json --weather 雨

  # 结构化 JSON（通过管道）
  echo '{"title":"标题","sections":[...]}' | python3 main.py --weather 雨
        """
    )
    parser.add_argument("text", nargs="?", default="",
                        help="纯文本内容（与 --json 互斥）")
    parser.add_argument("--preset", choices=["standard", "xhs", "hd"],
                        default="standard")
    parser.add_argument("--weather", default="晴",
                        help="天气状况")
    parser.add_argument("--file", "-f", default=None,
                        help="从文件读取内容（支持 .txt 或 .json）")

    args = parser.parse_args()

    # 获取内容
    if args.file:
        with open(args.file, "r", encoding="utf-8") as f:
            raw = f.read().strip()
    elif args.text.strip():
        raw = args.text.strip()
    else:
        raw = sys.stdin.read().strip()

    if not raw:
        print("错误：未提供文本内容", file=sys.stderr)
        sys.exit(1)

    # 智能检测：尝试解析为 JSON，失败则当作纯文本
    try:
        content = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        content = raw

    # 渲染
    renderer = NoteRenderer(args.preset)
    try:
        output_path, analysis = renderer.render(content, args.weather)
    except Exception as e:
        print(f"渲染失败: {e}", file=sys.stderr)
        import traceback; traceback.print_exc()
        sys.exit(1)

    # 输出
    img = Image.open(output_path)
    result = {
        "status": "ok",
        "output_path": output_path,
        "char_count": analysis["char_count"],
        "reading_minutes": analysis["reading_minutes"],
        "emotion": analysis["emotion"]["best"],
        "theme": analysis["theme"]["best"],
        "preset": args.preset,
        "weather": args.weather,
        "image_size": f"{renderer.width}x{img.size[1]}",
    }
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
