#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
静态站点生成器：读取分类后的数据，生成纯静态 GitHub Pages 站点。

生成内容:
  site/index.html        — 主页面（含内嵌最新曲目，客户端路由）
  site/assets/style.css  — 样式表
  site/assets/app.js     — 客户端逻辑（分页/搜索/分类/日期归档）
  site/data/tracks.json  — 全量曲目（精简字段，供客户端加载）
  site/data/stats.json   — 统计数字
  site/data/dates.json   — 日期归档列表
"""

import html
import json
import os
import shutil
from collections import defaultdict
from datetime import datetime, timezone, timedelta

# 北京时间（站点统计/30 天窗口/缓存版本均按 UTC+8 对齐；Actions runner 默认 UTC，须显式转换）
BEIJING_TZ = timezone(timedelta(hours=8))
BUILD_VER = "20261049"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(PROJECT_DIR, "data")
SITE_DIR = os.path.join(PROJECT_DIR, "site")

CLASSIFIED_JSON = os.path.join(DATA_DIR, "classified.json")
STATS_JSON = os.path.join(DATA_DIR, "stats.json")

PAGE_SIZE = 50
LATEST_ON_HOME = 30


def load_data():
    with open(CLASSIFIED_JSON, "r", encoding="utf-8") as f:
        tracks = json.load(f)
    with open(STATS_JSON, "r", encoding="utf-8") as f:
        stats = json.load(f)
    return tracks, stats


def build_minimal_tracks(tracks):
    """精简字段以减小 JSON 体积（不再输出直连地址 au，播放/下载统一走后端代理）。"""
    out = []
    for t in tracks:
        out.append({
            "i": t["id"],
            "n": t["filename"],
            "s": t.get("size_mib"),
            "t": t.get("time", ""),
            "f": 0 if t.get("format") == "single" else 1,
            "l": 0 if t.get("language") == "zh" else (1 if t.get("language") == "en" else 2),
            "d": t.get("date") or "",
            "u": t.get("source_url") or "",
        })
    return out


def build_dates_list(tracks):
    """构建日期归档列表（日期 -> 数量），按日期倒序。"""
    date_count = defaultdict(int)
    for t in tracks:
        d = t.get("date")
        if d:
            date_count[d] += 1
    return sorted(date_count.items(), key=lambda x: x[0], reverse=True)


def generate_css():
    return """/* ===== 9GDJ DJ 索引 — 深色简洁音乐站风格 ===== */
:root {
  --bg: #05050B;
  --bg-card: #181b21;
  --bg-hover: #1f232b;
  --border: #2a2e37;
  --text: #e4e6eb;
  --text-dim: #9ca3af;
  --text-faint: #6b7280;
  --accent: #FF2BD6;
  --accent-hover: #d91fb8;
  --accent-soft: rgba(255, 43, 214, 0.14);
  --warn: #f59e0b;
  --danger: #ef4444;
  --info: #3b82f6;
  --radius: 10px;
  --shadow: 0 2px 12px rgba(0,0,0,0.3);
}

* { margin: 0; padding: 0; box-sizing: border-box; }

body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
    "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.6;
  min-height: 100vh;
}

a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }

/* ── Header ── */
header {
  background: var(--bg-card);
  border-bottom: 1px solid var(--border);
  position: sticky;
  top: 0;
  z-index: 100;
  backdrop-filter: blur(8px);
}
.header-inner {
  max-width: 1200px;
  margin: 0 auto;
  padding: 12px 16px;
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}
.logo {
  font-size: 1.2rem;
  font-weight: 700;
  color: var(--accent);
  white-space: nowrap;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.logo-ico { display: block; flex-shrink: 0; filter: drop-shadow(0 0 6px rgba(255, 43, 214, 0.45)); }
.logo-text { background: linear-gradient(100deg, #4fd1c5 10%, #8b5cf6 90%); -webkit-background-clip: text; background-clip: text; color: transparent; }
.logo span { color: var(--text-dim); font-weight: 400; font-size: 0.82rem; }
nav { display: flex; gap: 6px; flex-wrap: wrap; }
nav a {
  padding: 6px 11px;
  border-radius: 6px;
  color: var(--text-dim);
  font-size: 0.88rem;
  transition: all 0.15s;
}
.nshort { display: none; }
.ashort { display: none; }
#search-open { display: none; }
nav a:hover, nav a.active {
  background: var(--accent-soft);
  color: var(--accent);
  text-decoration: none;
}
.auth-entry {
  background: none;
  border: none;
  color: var(--text-dim);
  font-size: 0.9rem;
  padding: 6px 14px;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s;
  font-family: inherit;
}
.auth-entry:hover {
  background: var(--accent-soft);
  color: var(--accent);
}

/* ── 搜索栏（Header 内嵌紧凑 · 与导航同排 · 玻璃同源）── */
.search-box {
  max-width: 260px;
  width: 100%;
  margin: 0;
  display: flex;
  align-items: center;
  flex: 1 1 220px;
  background: rgba(24, 27, 33, 0.82);
  border: 1px solid rgba(255, 43, 214, 0.25);
  border-radius: 10px;
  padding: 3px 3px 3px 12px;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25), inset 0 1px 0 rgba(255, 255, 255, 0.04);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  transition: border-color 0.2s, box-shadow 0.2s, background 0.2s;
}
.search-box:focus-within {
  border-color: rgba(255, 43, 214, 0.6);
  background: rgba(28, 32, 40, 0.92);
  box-shadow: 0 0 0 3px rgba(255, 43, 214, 0.12), 0 4px 14px rgba(0, 0, 0, 0.25);
}
.search-icon {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  margin-right: 8px;
  color: var(--text-faint);
  transition: color 0.2s;
}
.search-box:focus-within .search-icon { color: var(--accent); }
.search-box input {
  flex: 1;
  min-width: 0;
  padding: 8px 4px;
  border: none;
  background: transparent;
  color: var(--text);
  font-size: 0.85rem;
  outline: none;
}
.search-box input::placeholder { color: var(--text-faint); }
.search-clear {
  display: none;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 22px;
  height: 22px;
  margin: 0 2px;
  border: none;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.08);
  color: var(--text-faint);
  font-size: 0.9rem;
  line-height: 1;
  cursor: pointer;
  transition: all 0.2s;
  font-family: inherit;
}
.search-clear:hover { background: rgba(239, 68, 68, 0.18); color: var(--danger); }
.search-clear.show { display: flex; }

/* ── Main ── */
main {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px 20px 60px;
}

/* ── Hero 品牌区 ── */
.hero {
  position: relative;
  overflow: hidden;
  border-radius: 20px;
  padding: 34px 32px 30px;
  margin-bottom: 28px;
  background:
    radial-gradient(620px 240px at 12% 0%, rgba(255, 43, 214, 0.22), transparent 70%),
    radial-gradient(700px 260px at 88% 100%, rgba(139, 92, 246, 0.24), transparent 70%),
    linear-gradient(180deg, rgba(20, 24, 30, 0.9), rgba(12, 15, 20, 0.94));
  border: 1px solid rgba(255, 43, 214, 0.18);
  box-shadow: 0 10px 34px rgba(0, 0, 0, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
.hero::after {
  content: "";
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: linear-gradient(120deg, rgba(255, 43, 214, 0.06) 0%, transparent 40%, rgba(139, 92, 246, 0.07) 100%);
}
.hero-title { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; }
.hero-g {
  font-size: 2.7rem;
  font-weight: 800;
  letter-spacing: 1px;
  background: linear-gradient(100deg, #FF2BD6 8%, #ff5b9c 40%, #8b5cf6 92%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  filter: drop-shadow(0 2px 12px rgba(255, 43, 214, 0.3));
}
.hero-sub {
  font-size: 1.15rem;
  font-weight: 600;
  letter-spacing: 4px;
  color: var(--text-dim);
}
.hero-slogan { margin-top: 10px; font-size: 0.95rem; color: var(--text-dim); }
.hero-nums {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 12px;
  margin-top: 22px;
  max-width: 860px;
}
.hero-num {
  background: linear-gradient(180deg, rgba(24, 28, 35, 0.88), rgba(18, 21, 27, 0.92));
  border: 1px solid rgba(255, 43, 214, 0.16);
  border-radius: var(--radius);
  padding: 14px 10px;
  text-align: center;
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.22), inset 0 1px 0 rgba(255, 255, 255, 0.04);
  transition: transform 0.18s, border-color 0.18s, box-shadow 0.18s;
}
.hero-num:hover {
  transform: translateY(-3px);
  border-color: rgba(255, 43, 214, 0.45);
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.3), 0 0 0 1px rgba(255, 43, 214, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.06);
}
.hero-num-val {
  font-size: 1.45rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  background: linear-gradient(100deg, #4fd1c5, #8b5cf6);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.hero-num-lbl { font-size: 0.76rem; color: var(--text-dim); margin-top: 3px; }
@media (max-width: 1100px) {
  .hero-nums { grid-template-columns: repeat(3, 1fr); }
}
@media (max-width: 620px) {
  .hero-nums { grid-template-columns: repeat(2, 1fr); gap: 8px; }
  .hero-num { padding: 10px 6px; border-radius: 10px; }
  .hero-num-val { font-size: 1.15rem; }
  .hero-num-lbl { font-size: 0.7rem; margin-top: 2px; }
}

/* ── Stats Cards（固定列数保证对称：6 / 3 / 3 / 2，均能整除 6）── */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 14px;
  margin-bottom: 28px;
}
@media (max-width: 1100px) {
  .stats-grid { grid-template-columns: repeat(3, 1fr); }
}
.stat-card {
  background: linear-gradient(180deg, rgba(24, 28, 35, 0.88), rgba(18, 21, 27, 0.92));
  border: 1px solid rgba(255, 43, 214, 0.14);
  border-radius: var(--radius);
  padding: 18px 20px;
  text-align: center;
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.22), inset 0 1px 0 rgba(255, 255, 255, 0.04);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  transition: transform 0.18s, box-shadow 0.18s, border-color 0.18s;
}
.stat-card:hover {
  transform: translateY(-3px);
  border-color: rgba(255, 43, 214, 0.45);
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.3), 0 0 0 1px rgba(255, 43, 214, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.06);
}
.stat-card .num {
  font-size: 1.8rem;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
  background: linear-gradient(100deg, #4fd1c5, #8b5cf6, #ff2bd6);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  filter: drop-shadow(0 2px 10px rgba(79, 209, 197, 0.25));
}
.stat-card .label {
  font-size: 0.82rem;
  color: var(--text-dim);
  margin-top: 4px;
}

/* ── Section Title ── */
.section-title {
  font-size: 1.15rem;
  font-weight: 600;
  margin: 28px 0 14px;
  display: flex;
  align-items: center;
  gap: 10px;
}
.section-title::before {
  content: "";
  width: 4px;
  height: 20px;
  background: var(--accent);
  border-radius: 2px;
}

/* ── Track Table ── */
.track-table-wrap {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
  scrollbar-width: thin;
}
.track-table {
  width: 100%;
  min-width: 640px;
  border-collapse: collapse;
  font-size: 0.88rem;
}
.track-table th {
  background: var(--bg-hover);
  padding: 10px 14px;
  text-align: left;
  font-weight: 600;
  color: var(--text-dim);
  font-size: 0.8rem;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
  position: sticky;
  top: 0;
  z-index: 5;
  box-shadow: 0 1px 0 rgba(255, 255, 255, 0.03);
}
/* 播放中的曲目行高亮 */
.track-table tr.playing td { background: rgba(79, 209, 197, 0.07) !important; }
.track-table tr.playing .track-name { color: var(--accent); }
.track-table tr.playing .act-listen { background: var(--accent); color: #fff; box-shadow: 0 0 0 2px rgba(79, 209, 197, 0.25); }
.track-table td {
  padding: 10px 14px;
  border-bottom: 1px solid var(--border);
  vertical-align: middle;
}
.track-table tr:last-child td { border-bottom: none; }
.track-table tr {
  transition: background 0.15s, box-shadow 0.15s;
}
.track-table tr:hover {
  background: linear-gradient(90deg, rgba(255, 43, 214, 0.06), rgba(139, 92, 246, 0.06));
  box-shadow: inset 3px 0 0 var(--accent);
}
.track-table .track-name {
  color: var(--text);
  font-weight: 500;
  word-break: break-all;
  transition: color 0.15s;
}
.track-table .track-name:hover {
  color: var(--accent);
  text-shadow: 0 0 14px rgba(255, 43, 214, 0.35);
}
.track-table .col-id {
  color: var(--text-faint);
  font-size: 0.8rem;
  white-space: nowrap;
  width: 70px;
}
.track-table .col-size {
  color: var(--text-dim);
  white-space: nowrap;
  width: 90px;
}
.track-table .col-time {
  color: var(--text-dim);
  white-space: nowrap;
  width: 130px;
}
.track-table .col-tags { width: 120px; }

/* ── Action Buttons ── */
.track-table .col-actions { width: 130px; white-space: nowrap; }
.act-btn {
  display: inline-block;
  padding: 3px 12px;
  border-radius: 5px;
  font-size: 0.75rem;
  font-weight: 600;
  margin-right: 4px;
  text-decoration: none;
  font-family: inherit;
  cursor: pointer;
  transition: all 0.15s;
}
.act-listen {
  background: rgba(255, 43, 214, 0.15);
  color: #34d399;
  border: 1px solid rgba(255, 43, 214, 0.35);
}
.act-listen:hover { background: var(--accent); color: #fff; text-decoration: none; }
.act-download {
  background: rgba(255, 43, 214, 0.12);
  color: #34d399;
  border: 1px solid rgba(255, 43, 214, 0.35);
  transition: all 0.2s ease;
}
.act-download:hover {
  background: linear-gradient(135deg, #FF2BD6, #06b6d4);
  color: #fff;
  text-decoration: none;
  box-shadow: 0 3px 10px rgba(255, 43, 214, 0.4);
  transform: translateY(-1px);
}

/* ── 页内波纹播放器（仿 dj024：左控制+时间 / 中波形进度 / 右音量+循环+关闭；适配浏览器不遮挡）── */
body { padding-bottom: 76px; }
.player-bar {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(9, 13, 24, 0.94);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-top: 1px solid rgba(255, 43, 214, 0.28);
  padding: 9px 18px;
  display: flex;
  align-items: center;
  gap: 18px;
  z-index: 200;
  box-shadow: 0 -4px 26px rgba(0, 0, 0, 0.5);
}
/* 详情页内嵌模式：播放器替换"播放试听"按钮位置（不弹底部） */
.player-inline {
  position: static;
  border: 1px solid rgba(255, 43, 214, 0.28);
  border-radius: 14px;
  margin: 14px 0 4px;
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.35);
}
.player-left {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  flex-shrink: 0;
}
.player-mid {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.player-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
.player-info { min-width: 0; }
.player-name {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.player-status { font-size: 0.75rem; color: var(--warn); margin-top: 2px; }
.player-status a { color: var(--accent); text-decoration: underline; }
.player-wave {
  width: 100%;
  height: 46px;
  background: rgba(255, 43, 214, 0.05);
  border: 1px solid rgba(255, 43, 214, 0.18);
  border-radius: 10px;
  cursor: pointer;
  box-shadow: inset 0 0 20px rgba(255, 43, 214, 0.07);
}
.player-toggle {
  background: linear-gradient(135deg, #FF2BD6, #06b6d4);
  color: #fff;
  border: none;
  border-radius: 50%;
  width: 40px;
  height: 40px;
  font-size: 0.9rem;
  cursor: pointer;
  flex-shrink: 0;
  box-shadow: 0 3px 12px rgba(255, 43, 214, 0.4);
  transition: background 0.15s, transform 0.1s;
}
.player-toggle:hover { filter: brightness(1.12); transform: scale(1.06); }
.player-time {
  font-size: 0.72rem;
  color: var(--text-dim);
  white-space: nowrap;
  min-width: 84px;
  text-align: center;
}
.player-btn {
  background: rgba(255, 43, 214, 0.12);
  border: 1px solid rgba(255, 43, 214, 0.3);
  color: #a7f3d0;
  border-radius: 50%;
  width: 36px;
  height: 36px;
  font-size: 0.95rem;
  cursor: pointer;
  flex-shrink: 0;
  transition: all 0.15s;
}
.player-btn:hover { background: rgba(255, 43, 214, 0.25); }
.player-btn.on { background: var(--accent); color: #fff; border-color: var(--accent); }
.player-close {
  background: none;
  border: none;
  color: var(--text-dim);
  font-size: 1.3rem;
  cursor: pointer;
  padding: 4px 8px;
  line-height: 1;
}
.player-close:hover { color: var(--text); }

/* 详情页内嵌播放器：不展示关闭按钮与曲名（标题已展示曲名） */
.player-inline .player-close { display: none; }
.player-inline .player-name { display: none; }

/* 适配窄屏（不破版、不遮挡） */
@media (max-width: 860px) {
  body { padding-bottom: 70px; }
  .player-bar { padding: 8px 12px; gap: 12px; }
  .player-wave { height: 40px; }
  .player-status { display: none; }
  .player-toggle { width: 36px; height: 36px; }
}
@media (max-width: 620px) {
  .player-time { display: none; }
  .player-btn { width: 32px; height: 32px; font-size: 0.85rem; }
  .player-name { font-size: 0.75rem; }
}

/* ── Tags ── */
.tag {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 4px;
  font-size: 0.72rem;
  font-weight: 600;
  margin-right: 4px;
}
.tag-single { background: rgba(59,130,246,0.15); color: #60a5fa; }
.tag-mashup { background: rgba(245,158,11,0.15); color: #fbbf24; }
.tag-zh { background: rgba(16,185,129,0.15); color: #34d399; }
.tag-en { background: rgba(168,85,247,0.15); color: #c084fc; }
.tag-band { background: rgba(139,92,246,0.18); color: #c4b5fd; }

/* ── Pagination ── */
.pagination {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 6px;
  margin-top: 20px;
  flex-wrap: wrap;
}
.pagination button, .pagination span {
  padding: 6px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--bg-card);
  color: var(--text-dim);
  font-size: 0.85rem;
  cursor: pointer;
  transition: all 0.15s;
}
.pagination button:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--accent);
}
.pagination button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.pagination .current {
  background: var(--accent);
  color: #fff;
  border-color: var(--accent);
}
.pagination .page-info {
  border: none;
  background: none;
  color: var(--text-faint);
}

/* ── Loading ── */
.loading {
  text-align: center;
  padding: 60px 20px;
  color: var(--text-dim);
}
.loading .spinner {
  width: 36px;
  height: 36px;
  border: 3px solid var(--border);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
  margin: 0 auto 16px;
}
@keyframes spin { to { transform: rotate(360deg); } }

/* ── Not Found ── */
.notfound {
  text-align: center;
  padding: 80px 24px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  align-items: center;
}
.notfound .nf-title {
  font-size: 18px;
  font-weight: 700;
  color: var(--text);
}
.notfound .nf-desc {
  font-size: 14px;
  color: var(--text-dim);
  max-width: 480px;
  line-height: 1.6;
}
.notfound .nf-cta a {
  display: inline-block;
  margin-top: 6px;
  padding: 10px 22px;
  background: var(--accent);
  color: #fff;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
  transition: opacity 0.2s;
}
.notfound .nf-cta a:hover { opacity: 0.85; }

/* ── Date Archive ── */
.date-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 8px;
}
.date-item {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 14px;
  text-align: center;
  cursor: pointer;
  transition: all 0.15s;
}
.date-item:hover {
  border-color: var(--accent);
  text-decoration: none;
}
.date-item .d { font-weight: 600; font-size: 0.9rem; }
.date-item .c { font-size: 0.75rem; color: var(--text-dim); margin-top: 2px; }

/* ── 加载骨架屏 ── */
.skeleton-wrap { display: flex; flex-direction: column; gap: 8px; }
.skeleton-row {
  display: grid;
  grid-template-columns: 64px 1fr 90px 130px 120px;
  gap: 12px;
  padding: 14px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: linear-gradient(180deg, rgba(24, 28, 35, 0.7), rgba(16, 19, 25, 0.75));
}
.skeleton-row .sk {
  height: 13px;
  border-radius: 6px;
  background: linear-gradient(100deg, rgba(255, 255, 255, 0.05) 20%, rgba(255, 255, 255, 0.12) 40%, rgba(255, 255, 255, 0.05) 60%);
  background-size: 220% 100%;
  animation: sk-shimmer 1.3s linear infinite;
}
.sk-a { width: 40px; }
.sk-b { width: 100%; }
.sk-c { width: 70px; }
.sk-d { width: 90px; }
@keyframes sk-shimmer {
  0% { background-position: 120% 0; }
  100% { background-position: -120% 0; }
}
@media (prefers-reduced-motion: reduce) {
  .skeleton-row .sk { animation: none; }
}

/* ── Filter Bar ── */
.filter-bar {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
  flex-wrap: wrap;
  align-items: center;
}
.filter-bar select {
  padding: 7px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg-card);
  color: var(--text);
  font-size: 0.85rem;
  outline: none;
  cursor: pointer;
}
.filter-bar .result-count {
  margin-left: auto;
  color: var(--text-dim);
  font-size: 0.85rem;
}
.recent-hint {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin: 10px 0 4px;
  padding: 8px 14px;
  border-radius: 8px;
  background: rgba(255, 43, 214, 0.08);
  border: 1px dashed rgba(255, 43, 214, 0.35);
  color: var(--text-dim);
  font-size: 0.82rem;
  flex-wrap: wrap;
  text-align: center;
}
.recent-hint a { color: var(--accent); font-weight: 600; cursor: pointer; }

/* ── Footer ── */
footer {
  text-align: center;
  padding: 24px 20px;
  color: var(--text-faint);
  font-size: 0.8rem;
  border-top: 1px solid var(--border);
}

/* ── Breadcrumb ── */
.breadcrumb {
  font-size: 0.85rem;
  color: var(--text-dim);
  margin-bottom: 16px;
  display: flex;
  align-items: center;
  gap: 0;
  flex-wrap: wrap;
}
.breadcrumb a { color: var(--text-dim); }
.breadcrumb a:hover { color: var(--accent); }
.breadcrumb .sep { margin: 0 6px; }
.breadcrumb-back {
  background: none; border: 1px solid var(--border); color: var(--text-dim);
  border-radius: 8px; padding: 4px 12px; font-size: 0.8rem; cursor: pointer;
  margin-right: 10px; flex-shrink: 0;
}
.breadcrumb-back:hover { border-color: var(--accent); color: var(--accent); }
@media (max-width: 620px) {
  .breadcrumb-back { min-height: 38px; padding: 4px 14px; }
}

/* ── 首页入口双按钮 ── */
.home-links { display: flex; gap: 10px; margin-top: 16px; }
.home-links a {
  flex: 1; text-align: center; padding: 11px 14px;
  border-radius: 12px; font-size: 0.88rem; font-weight: 600;
  background: linear-gradient(180deg, rgba(24,28,35,.88), rgba(18,21,27,.92));
  border: 1px solid rgba(255,43,214,.16); color: var(--text);
  transition: all .18s; white-space: nowrap;
}
.home-links a:hover { border-color: rgba(255,43,214,.45); color: var(--accent); }
@media (max-width: 520px) {
  .home-links a { font-size: 0.78rem; padding: 10px 8px; }
}

/* ── 注册/登录模态框（白牌） ── */
.auth-overlay {
  position: fixed;
  inset: 0;
  background: rgba(5, 7, 12, 0.72);
  backdrop-filter: blur(6px);
  z-index: 400;
  display: none;
  align-items: center;
  justify-content: center;
}
.auth-overlay.show { display: flex; }
.auth-modal {
  width: min(420px, 92vw);
  max-height: 86vh;
  overflow-y: auto;
  background: linear-gradient(160deg, rgba(20,26,42,.96), rgba(10,14,24,.98));
  border: 1px solid rgba(124, 58, 237, 0.35);
  border-radius: 18px;
  box-shadow: 0 18px 60px rgba(0,0,0,0.65), 0 0 32px rgba(124,58,237,.18);
  overflow-x: hidden;
  overflow-y: auto;
  animation: authIn 0.22s ease-out;
}
@keyframes authIn {
  from { opacity: 0; transform: translateY(14px) scale(0.98); }
  to { opacity: 1; transform: none; }
}
.auth-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-bottom: 1px solid var(--border);
}
.auth-head .t {
  font-size: 1.02rem;
  font-weight: 700;
}
.auth-close {
  background: none;
  border: none;
  color: var(--text-dim);
  font-size: 1.35rem;
  cursor: pointer;
  line-height: 1;
  padding: 2px 8px;
}
.auth-close:hover { color: var(--text); }
.auth-tabs {
  display: flex;
  border-bottom: 1px solid var(--border);
}
.auth-tab {
  flex: 1;
  padding: 11px 0;
  text-align: center;
  background: none;
  border: none;
  color: var(--text-dim);
  font-size: 0.92rem;
  font-weight: 600;
  cursor: pointer;
  border-bottom: 2px solid transparent;
  transition: all 0.15s;
}
.auth-tab.on {
  color: var(--accent);
  border-bottom-color: var(--accent);
  text-shadow: 0 0 12px rgba(124,58,237,.45);
}
.auth-body { padding: 18px 20px 22px; }
.auth-field { margin-bottom: 13px; }
.auth-field label {
  display: block;
  font-size: 0.8rem;
  color: var(--text-dim);
  margin-bottom: 5px;
}
.auth-field input {
  width: 100%;
  padding: 9px 13px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--bg);
  color: var(--text);
  font-size: 0.9rem;
  outline: none;
  transition: border-color 0.15s;
}
.auth-field input:focus {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(124, 58, 237, 0.18);
}
.auth-submit {
  width: 100%;
  padding: 11px 0;
  border: none;
  border-radius: 11px;
  background: linear-gradient(135deg, #7c3aed, #06b6d4);
  color: #fff;
  font-size: 0.95rem;
  font-weight: 700;
  cursor: pointer;
  margin-top: 6px;
  box-shadow: 0 4px 18px rgba(124,58,237,.3);
  transition: opacity 0.15s, transform 0.15s;
}
.auth-submit:hover { transform: translateY(-1px); }
.auth-submit:disabled { opacity: 0.55; cursor: wait; transform: none; }
.auth-note {
  margin-top: 13px;
  font-size: 0.78rem;
  color: var(--text-faint);
  line-height: 1.7;
}
.auth-note b { color: var(--warn); font-weight: 600; }
.auth-note a { color: var(--accent); text-decoration: underline; }

/* ── 曲目详情页 ── */
.detail-wrap {
  background:
    radial-gradient(520px 180px at 8% 0%, rgba(255, 43, 214, 0.10), transparent 70%),
    radial-gradient(520px 200px at 92% 100%, rgba(139, 92, 246, 0.12), transparent 70%),
    linear-gradient(180deg, rgba(24, 28, 35, 0.96), rgba(14, 17, 23, 0.97));
  border: 1px solid rgba(255, 43, 214, 0.16);
  border-radius: 16px;
  padding: 24px 26px;
  max-width: 860px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
.detail-title {
  font-size: 1.18rem;
  font-weight: 700;
  color: var(--text);
  word-break: break-all;
  margin-bottom: 18px;
  line-height: 1.5;
}
.detail-meta {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 12px;
  margin-bottom: 20px;
}
.detail-meta .m {
  background: var(--bg);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px 14px;
}
.detail-meta .m .k {
  font-size: 0.75rem;
  color: var(--text-faint);
  margin-bottom: 4px;
}
.detail-meta .m .v {
  font-size: 0.95rem;
  font-weight: 600;
  color: var(--text);
  word-break: break-all;
}
/* 下载格：与 meta 卡片同高同宽，内嵌最早的高亮渐变按钮 */
.detail-meta .m.dl { padding: 6px; display: flex; align-items: stretch; }
.detail-meta .m.dl a.track-download {
  display: flex; align-items: center; justify-content: center; gap: 4px;
  width: 100%; border-radius: 8px;
  background: linear-gradient(135deg, #FF2BD6, #06b6d4);
  color: #fff; font-weight: 700; font-size: 0.85rem; text-decoration: none;
  box-shadow: 0 2px 10px rgba(255, 43, 214, 0.3);
  transition: all 0.2s ease;
}
.detail-meta .m.dl a.track-download:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 14px rgba(6, 182, 212, 0.45);
  filter: brightness(1.08);
}
/* 来源站链接（meta 下方，居中） */
.src-link {
  display: block; text-align: center; color: var(--accent);
  font-size: 0.82rem; margin-top: 16px;
}
.src-link:hover { text-decoration: underline; }

/* ── 详情页内嵌波纹播放器 ── */
.detail-player-box {
  background: rgba(9, 13, 24, 0.92);
  border: 1px solid rgba(255, 43, 214, 0.28);
  border-radius: 12px;
  padding: 14px 18px;
  display: flex;
  align-items: center;
  gap: 18px;
  flex-wrap: wrap;
  box-shadow: 0 4px 26px rgba(0, 0, 0, 0.35);
}

/* ── Toast 提示 ── */
.toast {
  position: fixed;
  right: 20px;
  bottom: 90px;
  background: var(--bg-card);
  border: 1px solid var(--accent);
  border-radius: 10px;
  padding: 12px 18px;
  font-size: 0.85rem;
  color: var(--text);
  box-shadow: 0 8px 30px rgba(0,0,0,0.5);
  z-index: 500;
  opacity: 0;
  transform: translateY(8px);
  transition: all 0.25s;
  max-width: 320px;
}
.toast.show { opacity: 1; transform: none; }
.toast a { color: var(--accent); text-decoration: underline; }

/* ── PWA 安装引导浮层 ── */
.pwa-tip {
  position: fixed; left: 12px; right: 12px;
  bottom: calc(88px + env(safe-area-inset-bottom, 0px));
  background: var(--bg-card); border: 1px solid var(--accent);
  border-radius: 14px; padding: 12px 14px;
  display: flex; align-items: center; gap: 10px;
  z-index: 300; box-shadow: 0 8px 30px rgba(0,0,0,.5);
  opacity: 0; transform: translateY(12px); transition: all .25s;
}
.pwa-tip.show { opacity: 1; transform: translateY(0); }
.pwa-tip-text { flex: 1; font-size: 0.85rem; line-height: 1.5; color: var(--text); }
.pwa-tip-btn {
  flex-shrink: 0; padding: 9px 16px;
  border: 1px solid var(--border); border-radius: 9px;
  background: var(--bg); color: var(--text-dim);
  font-size: 0.82rem; cursor: pointer; min-height: 40px;
}
.pwa-tip-btn.install { background: var(--accent); border-color: var(--accent); color: #fff; font-weight: 600; }

/* ── Responsive ── */
@media (max-width: 768px) {
  .header-inner { padding: 10px 14px; gap: 10px; }
  .search-box { max-width: 100%; margin-bottom: 16px; }
  main { padding: 16px 12px 40px; }
  .track-table .col-id, .track-table .col-tags { display: none; }
  .track-table th, .track-table td { padding: 8px 10px; font-size: 0.82rem; }
  .stat-card .num { font-size: 1.4rem; }
  .stats-grid { grid-template-columns: repeat(2, 1fr); }
  .player-bar { flex-wrap: wrap; padding: 8px 12px; }
  .player-wave { width: 100%; }
  .player-time { display: none; }
}

/* ── Responsive（移动端增强）── */
@media (max-width: 768px) {
  .header-inner { flex-wrap: nowrap; justify-content: space-between; align-items: center; gap: 4px; }
  .header-inner nav { order: 0; width: auto; display: flex; flex-wrap: nowrap; align-items: center; justify-content: center; gap: 1px; max-width: none; overflow: visible; }
  .header-inner nav a { white-space: nowrap; font-size: 0.68rem; padding: 2px 4px; flex-shrink: 0; }
  .header-inner nav .nfull { display: none; }
  .header-inner nav .nshort { display: inline; }
  .logo { font-size: 0.85rem; flex-shrink: 0; }
  .header-inner .afull { display: none !important; }
  .header-inner .ashort { display: inline-block !important; }
  .header-inner #auth-auto { padding: 2px 6px !important; font-size: 0.7rem !important; }
  .header-inner #auth-open { padding: 4px 7px !important; gap: 0 !important; font-size: 0 !important; }
  .header-inner #auth-open svg { width: 14px; height: 14px; }
  .header-inner #auth-logout { padding: 2px 7px !important; font-size: 0.7rem !important; }
  .header-inner #auth-user { padding: 2px 7px !important; font-size: 0.7rem !important; max-width: 76px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  #search-open { display: inline-flex; align-items: center; gap: 3px; flex-shrink: 0; background: linear-gradient(135deg, rgba(255, 43, 214, 0.15), rgba(6, 182, 212, 0.15)); border: 1px solid rgba(255, 43, 214, 0.35); color: var(--accent); border-radius: 8px; padding: 4px 8px; font-size: 0.72rem; font-weight: 600; cursor: pointer; }
  #search-open svg { width: 13px; height: 13px; }
  .search-box { position: absolute; top: 100%; left: 0; right: 0; z-index: 130; display: none; border-radius: 0 0 10px 10px; padding: 8px 10px; margin-top: 0; background: rgba(16, 18, 26, 0.98); border: 1px solid var(--border); box-shadow: 0 12px 24px rgba(0, 0, 0, 0.5); }
  .search-box.show { display: flex; }
  .detail-title { font-size: 1.08rem; }
  .detail-meta { grid-template-columns: repeat(2, 1fr); }
  .detail-player-box { padding: 12px; }
  .detail-player-box audio, .detail-player-box canvas, .detail-player-box > div { width: 100% !important; max-width: 100%; }
  .player-wave { height: 40px; }
}
@media (max-width: 520px) {
  .logo { font-size: 0.95rem; }
  .logo span { display: none; }
  .auth-entry { font-size: 0.68rem; padding: 2px 6px; }
  .header-inner { padding: 8px 10px; gap: 4px; }
  main { padding: 12px 8px 70px; }
  .search-box { max-width: none; margin-top: 0; border-radius: 8px; padding: 8px 10px; }
  .search-icon { margin-right: 4px; }
  .search-icon svg { width: 14px; height: 14px; }
  .search-box input { padding: 5px 2px; font-size: 0.82rem; min-width: 0; text-overflow: ellipsis; }
  .search-clear { width: 22px; height: 22px; font-size: 0.9rem; margin: 0 2px; }
  .search-box button { padding: 9px 14px; font-size: 0.8rem; border-radius: 8px; }
  .section-title { font-size: 1rem; margin: 18px 0 10px; }
  .hero { padding: 22px 16px 20px; border-radius: 14px; margin-bottom: 18px; }
  .hero-g { font-size: 1.7rem; }
  .hero-sub { font-size: 0.8rem; }
  .hero .hint { font-size: 0.72rem; }
  .track-table .col-time { display: none; }
  .track-table th, .track-table td { padding: 6px 6px; font-size: 0.75rem; }
  .track-table .col-actions { width: auto; }
  .track-table .col-actions .act-btn { padding: 5px 8px; font-size: 0.72rem; margin-left: 2px; }
  .track-table .col-size { font-size: 0.7rem; }
  .stat-card { padding: 10px 6px; }
  .stat-card .num { font-size: 1.15rem; }
  .stat-card .label { font-size: 0.68rem; }
  .detail-wrap { padding: 14px 12px; }
  .detail-title { font-size: 0.98rem; margin-bottom: 12px; }
  .detail-meta { grid-template-columns: 1fr 1fr; gap: 8px; }
  .detail-meta .m { padding: 8px 10px; }
  .detail-meta .m .v { font-size: 0.82rem; }
  .pagination { gap: 4px; margin-top: 14px; }
  .pagination button, .pagination span { padding: 5px 8px; font-size: 0.72rem; }
  footer { font-size: 0.68rem; padding: 12px 8px 80px; }
  .player-bar { padding: 6px 8px; gap: 8px; }
  .player-name { max-width: 40vw; }
  .player-btn { width: 30px; height: 30px; font-size: 0.8rem; }
  .toast { left: 10px; right: 10px; }
}

/* ── 手机端深度优化（≤620px：列表卡片化、大触控）── */
@media (max-width: 620px) {
  /* 表格 → 卡片流 */
  .track-table-wrap { overflow: visible; }
  .track-table, .track-table thead, .track-table tbody, .track-table tr, .track-table td { display: block; width: 100%; min-width: 0 !important; box-sizing: border-box; }
  .track-table thead { display: none; }
  .track-table tr { position: relative; border: 1px solid var(--border); border-radius: 12px; margin-bottom: 12px; padding: 12px 12px 12px 46px; background: var(--bg-card); }
  .track-table tr:hover { background: var(--bg-card); }
  .track-table td { border: none !important; padding: 2px 0 !important; font-size: 0.8rem !important; }
  .track-table .col-id { position: absolute; left: 12px; top: 14px; display: block !important; font-size: 0.68rem !important; color: var(--text-faint); }
  /* 名称：主标题 */
  .track-table tr > td:nth-child(2) { padding-right: 0 !important; }
  .track-table .track-name { display: block; font-size: 0.92rem; font-weight: 600; line-height: 1.4; color: var(--text); }
  /* 大小 + 时间：同行动态展示 */
  .track-table .col-size, .track-table .col-time { display: inline-block !important; font-size: 0.72rem !important; color: var(--text-dim); margin-right: 12px; }
  .track-table .col-size::before { content: "大小 "; color: var(--text-faint); }
  .track-table .col-time::before { content: "入库 "; color: var(--text-faint); }
  /* 标签 */
  .track-table .col-tags { display: block !important; margin-top: 6px; }
  /* 操作：全宽双按钮 */
  .track-table .col-actions { display: flex !important; gap: 10px; margin-top: 10px; padding-top: 10px !important; border-top: 1px dashed var(--border) !important; }
  .track-table .col-actions .act-btn { flex: 1; text-align: center; padding: 11px 0; font-size: 0.88rem; border-radius: 10px; margin-left: 0 !important; }
  .track-table .col-actions .act-listen { background: var(--accent-soft); color: var(--accent); }
  .track-table .col-actions .act-download { background: linear-gradient(135deg, #FF2BD6, #06b6d4); color: #fff; }

  /* 统计：3 列紧凑 */
  .stats-grid { grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 20px; }
  .stat-card { padding: 10px 4px; border-radius: 10px; }
  .stat-card .num { font-size: 1.1rem; }
  .stat-card .label { font-size: 0.64rem; margin-top: 2px; }

  /* 骨架屏：卡片化 */
  .skeleton-row { grid-template-columns: 1fr; gap: 8px; padding: 12px; border-radius: 12px; }
  .skeleton-row .sk-a, .skeleton-row .sk-c, .skeleton-row .sk-d { width: 100%; }

  /* 详情页 */
  .detail-wrap { padding: 14px 12px; }
  .detail-title { font-size: 0.95rem; }
  .detail-meta { grid-template-columns: 1fr 1fr; gap: 8px; }
  .detail-meta .m { padding: 8px 10px; }
  .detail-meta .m .v { font-size: 0.8rem; }
  .detail-meta .m.dl a.track-download { font-size: 0.82rem; }
  .src-link { font-size: 0.75rem; margin-top: 12px; }

  /* iOS 输入框防自动放大 */
  .search-box input { font-size: 16px; }
  .filter-bar select { font-size: 16px; }

  /* 详情页播放器：大触控 */
  .detail-player-box button { min-width: 46px; min-height: 46px; }
  .detail-player-box .dp-time { font-size: 0.8rem; }

  /* 底部播放器：安全区 */
  .player-bar { padding-bottom: calc(8px + env(safe-area-inset-bottom, 0px)); }
  body { padding-bottom: calc(78px + env(safe-area-inset-bottom, 0px)); }
  .player-name { max-width: 38vw; }
  .player-btn { width: 34px; height: 34px; font-size: 0.85rem; }

  header nav { display: flex; }
  .header-inner { justify-content: space-between; }
  footer { padding-bottom: calc(16px + env(safe-area-inset-bottom, 0px)); }
}

/* 更小屏（≤380px）：进一步收紧 */
@media (max-width: 380px) {
  .track-table .col-time { display: none !important; }
  .stats-grid { grid-template-columns: repeat(2, 1fr); }
  .logo { font-size: 0.9rem; }
  .auth-entry { font-size: 0.64rem; }
}
"""


def generate_js(total_tracks, page_size, latest_ids):
    """生成客户端 JS。latest_ids 是首页预载曲目的 id 列表。"""
    return f"""/* ===== 9GDJ DJ 索引 — 客户端逻辑 ===== */
(function() {{
  'use strict';

  const PAGE_SIZE = {page_size};
  let ALL_TRACKS = null;
  let STATS = null;
  let DATES = null;
  let currentPage = 1;
  let filtered = null;

  const FORMAT_NAMES = ['单曲', '串烧'];
  const LANG_NAMES = ['中文', '英文'];

  // ── 工具 ──
  function $(sel) {{ return document.querySelector(sel); }}
  function el(tag, attrs, children) {{
    const e = document.createElement(tag);
    if (attrs) for (const k in attrs) {{
      if (k === 'class') e.className = attrs[k];
      else if (k === 'text') e.textContent = attrs[k];
      else e.setAttribute(k, attrs[k]);
    }}
    if (children) children.forEach(c => e.appendChild(c));
    return e;
  }}

  function getQuery() {{
    const q = {{}};
    new URLSearchParams(window.location.search).forEach((v, k) => q[k] = v);
    return q;
  }}

  function setQuery(params) {{
    const sp = new URLSearchParams();
    for (const k in params) {{
      const v = params[k];
      if (v === '' || v === null || v === undefined) continue;
      sp.set(k, v);
    }}
    const qs = sp.toString();
    const url = qs ? '?' + qs : window.location.pathname;
    window.history.pushState({{}}, '', url);
  }}

  // 数据文件双通道：优先 API 代理（CF 边缘缓存加速），失败回退相对路径（GitHub Pages 同源）
  function fetchData(path) {{
    const urls = [];
    if (!LOCAL_MODE && window.API_BASE) urls.push(window.API_BASE + '/' + path);
    urls.push(path);
    let lastErr = null;
    return new Promise(function (resolve, reject) {{
      let i = 0;
      function next() {{
        if (i >= urls.length) return reject(lastErr || new Error('数据加载失败'));
        const ctrl = new AbortController();
        const timer = setTimeout(function () {{ ctrl.abort(); lastErr = new Error('加载超时'); next(); }}, 12000);
        fetch(urls[i++], {{ signal: ctrl.signal }}).then(function (r) {{
          clearTimeout(timer);
          if (r.ok) return resolve(r.json());
          lastErr = new Error('HTTP ' + r.status);
          next();
        }}).catch(function (e) {{ clearTimeout(timer); if (e && e.name === 'AbortError') return; lastErr = e; next(); }});
      }}
      next();
    }});
  }}

  // IndexedDB 本地缓存：全量索引一次性下载，之后搜索/详情/分类秒开
  const IDB = (function () {{
    const DB_NAME = '9gdj-idx', STORE = 'kv';
    let dbPromise = null;
    function open() {{
      if (dbPromise) return dbPromise;
      dbPromise = new Promise(function (resolve) {{
        try {{
          const req = indexedDB.open(DB_NAME, 1);
          req.onupgradeneeded = function () {{ try {{ req.result.createObjectStore(STORE); }} catch (e) {{}} }};
          req.onsuccess = function () {{ resolve(req.result); }};
          req.onerror = function () {{ resolve(null); }};
          req.onblocked = function () {{ resolve(null); }};
        }} catch (e) {{ resolve(null); }}
      }});
      return dbPromise;
    }}
    return {{
      get: function (key) {{
        return open().then(function (db) {{
          if (!db) return null;
          return new Promise(function (resolve) {{
            try {{
              const r = db.transaction(STORE, 'readonly').objectStore(STORE).get(key);
              r.onsuccess = function () {{ resolve(r.result || null); }};
              r.onerror = function () {{ resolve(null); }};
            }} catch (e) {{ resolve(null); }}
          }});
        }});
      }},
      set: function (key, val) {{
        return open().then(function (db) {{
          if (!db) return;
          try {{ db.transaction(STORE, 'readwrite').objectStore(STORE).put(val, key); }} catch (e) {{}}
        }});
      }}
    }};
  }})();

  // ── 数据加载 ──
  async function loadData() {{
    // 首屏只加载统计与日期（小文件）；tracks.json 全量数据懒加载（搜索/分类/详情首次需要时）
    try {{
      const [s, d] = await Promise.all([
        fetchData('data/stats.json'),
        fetchData('data/dates.json')
      ]);
      STATS = s;
      DATES = d;
      return true;
    }} catch (e) {{
      showLoading('数据加载失败: ' + e.message);
      return false;
    }}
  }}

  // 懒加载曲目数据：format/lang 命中分片（tracks-single[-zh|en]/mashup.json），否则拉全量（搜索/全部/其他语言）
  let TRACKS_PROMISE = null;
  const SPLIT_CACHE = {{}};
  function splitFileName(fmt, lang) {{
    if (fmt === 'single' && (lang === 'zh' || lang === 'en')) return 'data/tracks-single-' + lang + '.json';
    if (fmt === 'single') return 'data/tracks-single.json';
    if (fmt === 'mashup') return 'data/tracks-mashup.json';
    return '';
  }}
  function ensureTracks(fmt, lang) {{
    const file = splitFileName(fmt, lang);
    if (file) {{
      if (SPLIT_CACHE[file]) return Promise.resolve(SPLIT_CACHE[file]);
      if (!SPLIT_CACHE['p-' + file]) {{
        SPLIT_CACHE['p-' + file] = fetchData(file)
          .then(t => {{ SPLIT_CACHE[file] = t; return t; }})
          .catch(e => {{ SPLIT_CACHE['p-' + file] = null; throw e; }});
      }}
      return SPLIT_CACHE['p-' + file];
    }}
    if (ALL_TRACKS) return Promise.resolve(ALL_TRACKS);
    if (!TRACKS_PROMISE) {{
      // 优先读 IndexedDB 本地缓存（秒开），无缓存再下载并写入缓存
      TRACKS_PROMISE = IDB.get('tracks').then(function (cached) {{
        // 缓存过期校验：缓存内最新入库日期与 stats.latest_date 一致才复用，否则丢弃缓存重新拉取
        if (cached && cached.length) {{
          let cachedLatest = null;
          for (let _i = 0; _i < cached.length; _i++) {{ const _dd = cached[_i].d; if (_dd && _dd > cachedLatest) cachedLatest = _dd; }}
          if (STATS && STATS.latest_date && cachedLatest === STATS.latest_date) {{ ALL_TRACKS = cached; return cached; }}
        }}
        return fetchData('data/tracks.json');
      }}).then(function (t) {{
        ALL_TRACKS = t;
        try {{ IDB.set('tracks', t); }} catch (e) {{}}
        return t;
      }}).catch(function (e) {{
        TRACKS_PROMISE = null;
        throw e;
      }});
    }}
    return TRACKS_PROMISE;
  }}
  // 最近 30 天轻量数据（列表首屏秒开；翻页越界/搜索/日期再拉全量）
  let RECENT = null;
  let RECENT_PROMISE = null;
  let FORCE_FULL = false;
  function ensureRecent() {{
    if (RECENT) return Promise.resolve(RECENT);
    if (!RECENT_PROMISE) {{
      RECENT_PROMISE = fetchData('data/tracks-recent.json')
        .then(t => {{ RECENT = t; return t; }})
        .catch(e => {{ RECENT_PROMISE = null; throw e; }});
    }}
    return RECENT_PROMISE;
  }}

  function findTrackById(id) {{
    if (ALL_TRACKS) {{
      const t = ALL_TRACKS.find(x => String(x.i) === String(id));
      if (t) return Promise.resolve(t);
    }}
    if (RECENT) {{
      const t = RECENT.find(x => String(x.i) === String(id));
      if (t) return Promise.resolve(t);
    }}
    for (const k in SPLIT_CACHE) {{
      const t = SPLIT_CACHE[k] && SPLIT_CACHE[k].find ? SPLIT_CACHE[k].find(x => String(x.i) === String(id)) : null;
      if (t) return Promise.resolve(t);
    }}
    const lt = window.__LATEST__ || [];
    const t2 = lt.find(x => String(x.i) === String(id));
    if (t2) return Promise.resolve(t2);
    // 详情直达兜底：先加载最近 30 天秒查；查不到读本地缓存；仍无则拉全量（带提示，避免白屏等待）
    return ensureRecent().then(function (arr) {{
      const t3 = arr.find(x => String(x.i) === String(id));
      if (t3) return t3;
      return IDB.get('tracks').then(function (cached) {{
        if (cached && cached.length) {{
          let cachedLatest = null;
          for (let _i = 0; _i < cached.length; _i++) {{ const _dd = cached[_i].d; if (_dd && _dd > cachedLatest) cachedLatest = _dd; }}
          if (STATS && STATS.latest_date && cachedLatest === STATS.latest_date) {{
            ALL_TRACKS = cached;
            const t4 = cached.find(x => String(x.i) === String(id));
            if (t4) return t4;
          }}
        }}
        showLoading('正在加载全量曲目索引（首次约 10MB，加载后本地缓存，之后秒开）…');
        return ensureTracks().then(function (arr2) {{
          return arr2.find(x => String(x.i) === String(id)) || null;
        }});
      }});
    }}).catch(function () {{
      return ensureTracks().then(function (arr2) {{
        return arr2.find(x => String(x.i) === String(id)) || null;
      }});
    }});
  }}

  function showLoading(msg) {{
    const m = $('#main');
    if (!msg) {{
      // 无参数：表格骨架屏（列表加载）
      m.innerHTML = '<div class="skeleton-wrap">' +
        Array.from({{length: 6}}, function () {{
          return '<div class="skeleton-row"><div class="sk sk-a"></div><div class="sk sk-b"></div><div class="sk sk-c"></div><div class="sk sk-d"></div><div class="sk sk-b" style="width:70%"></div></div>';
        }}).join('') + '</div>';
      return;
    }}
    m.innerHTML = '<div class="loading"><div class="spinner"></div>' + msg + '</div>';
  }}
  function hideLoading() {{ $('#main').innerHTML = ''; }}

  // ── 渲染曲目表格 ──
  function renderTrackTable(tracks, container, opts) {{
    opts = opts || {{}};
    if (!tracks || tracks.length === 0) {{
      container.innerHTML = '<div class="loading">没有找到匹配的曲目</div>';
      return;
    }}
    const wrap = el('div', {{class: 'track-table-wrap'}});
    const table = el('table', {{class: 'track-table'}});
    const thead = el('thead');
    thead.appendChild(el('tr', null, [
      el('th', {{text: '#'}}),
      el('th', {{text: '文件名'}}),
      el('th', {{text: '大小'}}),
      el('th', {{text: '时间'}}),
      el('th', {{text: '标签'}}),
      el('th', {{text: '操作'}}),
    ]));
    table.appendChild(thead);
    const tbody = el('tbody');
    tracks.forEach(t => {{
      const tr = el('tr');
      tr.appendChild(el('td', {{class: 'col-id', text: t.i}}));
      const nameTd = el('td');
      const nameA = el('a', {{
        href: '?id=' + t.i,
        class: 'track-name',
        text: t.n
      }});
      nameA.dataset.id = t.i;
      nameTd.appendChild(nameA);
      tr.appendChild(nameTd);
      tr.appendChild(el('td', {{class: 'col-size', text: t.s != null ? t.s + ' MiB' : '-'}}));
      tr.appendChild(el('td', {{class: 'col-time', text: t.t}}));
      const tagTd = el('td', {{class: 'col-tags'}});
      tagTd.appendChild(el('span', {{class: 'tag tag-' + (t.f === 1 ? 'mashup' : 'single'), text: FORMAT_NAMES[t.f]}}));
      tagTd.appendChild(el('span', {{class: 'tag tag-' + (t.l === 0 ? 'zh' : 'en'), text: LANG_NAMES[t.l]}}));
      tr.appendChild(tagTd);
      const actTd = el('td', {{class: 'col-actions'}});
      const dlUrl = buildDlUrl(t);
      const listenBtn = el('button', {{type: 'button', class: 'act-btn act-listen', text: '试听'}});
      listenBtn.dataset.id = t.i;
      listenBtn.dataset.name = t.n;
      listenBtn.dataset.au = t.au || '';
      actTd.appendChild(listenBtn);
      actTd.appendChild(el('a', {{href: dlUrl, class: 'act-btn act-download', text: '下载', download: t.n}}));
      tr.appendChild(actTd);
      tbody.appendChild(tr);
    }});
    table.appendChild(tbody);
    wrap.appendChild(table);
    container.appendChild(wrap);
  }}

  // ── 分页 ──
  function renderPagination(total, page, container, onChange) {{
    const totalPages = Math.ceil(total / PAGE_SIZE) || 1;
    const pag = el('div', {{class: 'pagination'}});

    const prev = el('button', {{text: '上一页'}});
    prev.disabled = page <= 1;
    prev.onclick = () => onChange(page - 1);
    pag.appendChild(prev);

    // 页码逻辑：显示当前页附近
    const pages = [];
    const range = 2;
    for (let p = 1; p <= totalPages; p++) {{
      if (p === 1 || p === totalPages || (p >= page - range && p <= page + range)) {{
        pages.push(p);
      }} else if (pages[pages.length - 1] !== '...') {{
        pages.push('...');
      }}
    }}
    pages.forEach(p => {{
      if (p === '...') {{
        pag.appendChild(el('span', {{class: 'page-info', text: '...'}}));
      }} else {{
        const btn = el('button', {{text: p, class: p === page ? 'current' : ''}});
        btn.onclick = () => onChange(p);
        pag.appendChild(btn);
      }}
    }});

    const next = el('button', {{text: '下一页'}});
    next.disabled = page >= totalPages;
    next.onclick = () => onChange(page + 1);
    pag.appendChild(next);

    pag.appendChild(el('span', {{class: 'page-info', text: page + '/' + totalPages + ' 页 · 共 ' + total + ' 条'}}));
    container.appendChild(pag);
  }}

  // ── 首页 ──
  function renderHome() {{
    const m = $('#main');
    m.innerHTML = '';

    // Hero 品牌区（渐变字标 + 标语 + 数字滚动）
    const hero = el('div', {{class: 'hero'}});
    const hTitle = el('div', {{class: 'hero-title'}});
    hTitle.appendChild(el('span', {{class: 'hero-g', text: '9GDJ'}}));
    hTitle.appendChild(el('span', {{class: 'hero-sub', text: 'DJ INDEX'}}));
    hero.appendChild(hTitle);
    hero.appendChild(el('div', {{class: 'hero-slogan', text: '每日更新 · 互联网公开舞曲索引 · 打开即听即下'}}));
    const heroNums = el('div', {{class: 'hero-nums'}});
    const nums = [
      [STATS.total, '曲目总数', '?view=all'],
      [STATS.format.single || 0, '单曲', '?format=single'],
      [STATS.format.mashup || 0, '串烧', '?format=mashup'],
      [STATS.language.zh || 0, '中文', '?lang=zh'],
      [STATS.language.en || 0, '英文', '?lang=en'],
      [STATS.today_count || 0, '今日新增', '?view=dates'],
    ];
    nums.forEach(function (it) {{
      const cell = el('a', {{href: it[2], class: 'hero-num', title: '点击查看'}});
      const nEl = el('div', {{class: 'hero-num-val', text: '0'}});
      cell.appendChild(nEl);
      cell.appendChild(el('div', {{class: 'hero-num-lbl', text: it[1]}}));
      heroNums.appendChild(cell);
      const target = it[0] || 0;
      const dur = 900;
      const t0 = performance.now();
      (function tick(now) {{
        const p = Math.min(1, (now - t0) / dur);
        const eased = 1 - Math.pow(1 - p, 3);
        nEl.textContent = Math.round(target * eased).toLocaleString();
        if (p < 1) requestAnimationFrame(tick);
      }})(t0);
    }});
    hero.appendChild(heroNums);
    m.appendChild(hero);

    // 最新入库（tracks 未加载时用页面内嵌 __LATEST__，首屏秒开）
    m.appendChild(el('div', {{class: 'section-title', text: '最新入库'}}));
    const latest = (ALL_TRACKS || window.__LATEST__ || []).slice(0, {LATEST_ON_HOME});
    renderTrackTable(latest, m);

    // 底部入口：全部曲目 / 日期归档（双按钮一行）
    const homeLinks = el('div', {{class: 'home-links'}});
    homeLinks.appendChild(el('a', {{href: '?view=all', text: '全部曲目'}}));
    homeLinks.appendChild(el('a', {{href: '?view=dates', text: '日期归档 · ' + DATES.length + ' 天'}}));
    m.appendChild(homeLinks);

    updateNav('home');
  }}

  // ── 列表视图（分类/搜索/全部）──
  async function renderList() {{
    const q = getQuery();
    const m = $('#main');
    const page = parseInt(q.page) || 1;
    const splitFile = splitFileName(q.format, q.lang);
    // 搜索栏与当前分类同步
    try {{
      const si = document.getElementById('search-input');
      if (si) {{
        const sc = (q.format === 'mashup' ? '串烧' : q.format === 'single' ? '单曲' : '') + (q.lang === 'zh' ? '中文' : q.lang === 'en' ? '英文' : '');
        si.placeholder = sc ? ('搜索 ' + sc + ' 曲目名...') : '搜索曲目名...';
      }}
    }} catch (e) {{}}
    // 切换视图时先显示骨架屏（数据就绪后被下方渲染覆盖）
    m.innerHTML = '';
    showLoading();
    // 首屏优先最近 30 天轻量数据（秒开）；搜索/日期/强制全部/翻页越界才拉全量
    let usingRecent = false;
    if (q.q || q.date || FORCE_FULL) {{
      if (q.q && !FORCE_FULL) {{
        // 搜索优先最近 30 天秒出；近 30 天无命中再自动拉全量（避免历史数据遗漏）
        try {{
          await ensureRecent();
          const kw = q.q.toLowerCase();
          const recentHit = RECENT.filter(t => t.n.toLowerCase().includes(kw));
          if (recentHit.length > 0) {{
            usingRecent = true;
          }} else {{
            showLoading('近 30 天未找到，正在搜索全部历史…');
            await ensureTracks(q.format, q.lang);
          }}
        }} catch (e) {{
          await ensureTracks(q.format, q.lang);
        }}
      }} else {{
        await ensureTracks(q.format, q.lang);
      }}
    }} else {{
      try {{
        await ensureRecent();
        const recentPages = Math.max(1, Math.ceil(RECENT.length / PAGE_SIZE));
        if (page <= recentPages) {{
          usingRecent = true;
        }} else {{
          await ensureTracks(q.format, q.lang);
        }}
      }} catch (e) {{
        await ensureTracks(q.format, q.lang);
      }}
    }}
    m.innerHTML = '';

    // 面包屑
    const bc = el('div', {{class: 'breadcrumb'}});
    bc.appendChild(el('a', {{href: '?', text: '首页'}}));
    bc.appendChild(el('span', {{class: 'sep', text: '/'}}));
    let title = '全部曲目';
    if (q.format) title = (q.format === 'mashup' ? '串烧' : '单曲');
    if (q.lang) title = (q.lang === 'zh' ? '中文' : '英文') + title;
    if (q.q) title = '搜索: "' + q.q + '"';
    if (q.date) title = q.date + ' 入库';
    bc.appendChild(el('span', {{text: title}}));
    m.appendChild(bc);

    // 过滤（recent 首屏数据 / format/lang 分片 / 全量）
    let result = usingRecent ? RECENT : (ALL_TRACKS || SPLIT_CACHE[splitFile] || []);
    if (q.format) result = result.filter(t => (q.format === 'mashup' ? t.f === 1 : t.f === 0));

    if (q.lang) result = result.filter(t => (q.lang === 'zh' ? t.l === 0 : t.l === 1));
    if (q.date) result = result.filter(t => t.d === q.date);
    if (q.q) {{
      const kw = q.q.toLowerCase();
      result = result.filter(t => t.n.toLowerCase().includes(kw));
    }}
    filtered = result;

    // 修复：recent 首屏数据无匹配（如近 30 天无英文串烧入库）时自动加载全量重筛
    if (usingRecent && result.length === 0 && (q.format || q.lang)) {{
      try {{
        const full = await ensureTracks(q.format, q.lang);
        result = full || [];
        if (q.format) result = result.filter(t => (q.format === 'mashup' ? t.f === 1 : t.f === 0));
        if (q.lang) result = result.filter(t => (q.lang === 'zh' ? t.l === 0 : t.l === 1));
        if (q.date) result = result.filter(t => t.d === q.date);
        if (q.q) {{
          const kw = q.q.toLowerCase();
          result = result.filter(t => t.n.toLowerCase().includes(kw));
        }}
        usingRecent = false;
        filtered = result;
      }} catch (e) {{ /* 保持空结果 */ }}
    }}

    // 过滤栏
    const bar = el('div', {{class: 'filter-bar'}});
    const fmtSel = el('select');
    [['', '全部格式'], ['single', '单曲'], ['mashup', '串烧']].forEach(([v, label]) => {{
      const o = el('option', {{value: v, text: label}});
      if (q.format === v) o.selected = true;
      fmtSel.appendChild(o);
    }});
    fmtSel.onchange = () => {{ const nq = getQuery(); nq.format = fmtSel.value; if(!nq.format) delete nq.format; nq.page=1; setQuery(nq); renderList(); }};
    bar.appendChild(fmtSel);

    const langSel = el('select');
    [['', '全部语言'], ['zh', '中文'], ['en', '英文']].forEach(([v, label]) => {{
      const o = el('option', {{value: v, text: label}});
      if (q.lang === v) o.selected = true;
      langSel.appendChild(o);
    }});
    langSel.onchange = () => {{ const nq = getQuery(); nq.lang = langSel.value; if(!nq.lang) delete nq.lang; nq.page=1; setQuery(nq); renderList(); }};
    bar.appendChild(langSel);

    bar.appendChild(el('span', {{class: 'result-count', text: (usingRecent ? '最近 30 天 · 共 ' : '共 ') + result.length.toLocaleString() + ' 条'}}));
    m.appendChild(bar);

    // 最近模式提示条（可一键加载全部历史/搜索全部历史）
    if (usingRecent) {{
      const hint = el('div', {{class: 'recent-hint'}});
      hint.innerHTML = (q.q
        ? '已搜索最近 30 天入库曲目 · <a href="javascript:;" id="load-full">搜索全部历史</a>'
        : '当前显示最近 30 天入库曲目 · <a href="javascript:;" id="load-full">加载全部历史</a>');
      const lf = hint.querySelector('#load-full');
      lf.onclick = function () {{ FORCE_FULL = true; renderList(); }};
      m.appendChild(hint);
    }}

    // 分页
    const start = (page - 1) * PAGE_SIZE;
    const pageTracks = result.slice(start, start + PAGE_SIZE);
    renderTrackTable(pageTracks, m);
    renderPagination(result.length, page, m, (p) => {{
      const nq = getQuery(); nq.page = p; setQuery(nq); renderList();
      window.scrollTo({{top: 0, behavior: 'smooth'}});
    }});

    updateNav(q.format === 'mashup' ? 'mashup' : q.format === 'single' ? 'single' : (q.q || q.date ? 'list' : 'all'));
    // 从详情返回时恢复列表滚动位置
    const savedScroll = sessionStorage.getItem('dj_list_scroll');
    if (savedScroll) {{
      sessionStorage.removeItem('dj_list_scroll');
      setTimeout(function() {{ window.scrollTo(0, parseInt(savedScroll) || 0); }}, 60);
    }}
  }}

  // ── 日期归档 ──
  function renderDates() {{
    const m = $('#main');
    m.innerHTML = '';
    const bc = el('div', {{class: 'breadcrumb'}});
    bc.appendChild(el('a', {{href: '?', text: '首页'}}));
    bc.appendChild(el('span', {{class: 'sep', text: '/'}}));
    bc.appendChild(el('span', {{text: '日期归档'}}));
    m.appendChild(bc);
    m.appendChild(el('div', {{class: 'section-title', text: '按入库日期浏览 (' + DATES.length + ' 天)'}}));
    const grid = el('div', {{class: 'date-grid'}});
    DATES.forEach(([d, count]) => {{
      const item = el('a', {{href: '?date=' + d, class: 'date-item'}});
      item.appendChild(el('div', {{class: 'd', text: d}}));
      item.appendChild(el('div', {{class: 'c', text: count + ' 首'}}));
      grid.appendChild(item);
    }});
    m.appendChild(grid);
    updateNav('dates');
  }}

  // ── 曲目详情（站内底层页）──
  async function renderDetail(id) {{
    const m = $('#main');
    m.innerHTML = '';
    if (!ALL_TRACKS && !(window.__LATEST__ || []).some(x => String(x.i) === String(id))) showLoading('正在加载曲目数据...');
    let t;
    try {{ t = await findTrackById(id); }} catch (e) {{ showLoading('数据加载失败: ' + e.message); return; }}
    if (!t) {{
      const ld = m.querySelector('.loading');
      if (ld) m.removeChild(ld);
      const nf = el('div', {{class: 'notfound'}});
      nf.appendChild(el('p', {{class: 'nf-title', text: '抱歉，没有找到编号 ' + id + ' 的曲目'}}));
      nf.appendChild(el('p', {{class: 'nf-desc', text: '它可能刚刚入库、数据还在同步中，请稍后刷新重试；若反复出现，说明该曲目可能已失效或已下架。'}}));
      const cta = el('p', {{class: 'nf-cta'}});
      cta.appendChild(el('a', {{href: '?', text: '← 返回首页继续浏览'}}));
      nf.appendChild(cta);
      m.appendChild(nf);
      return;
    }}
    // 找到曲目后移除 loading（直接访问详情页时可能残留，防止"正在加载"一直显示）
    const ldx = m.querySelector('.loading');
    if (ldx) m.removeChild(ldx);
    const bc = el('div', {{class: 'breadcrumb'}});
    const backBtn = el('button', {{type: 'button', class: 'breadcrumb-back', text: '← 返回'}});
    backBtn.onclick = function() {{ if (window.history.length > 1) window.history.back(); else location.href = '?'; }};
    bc.appendChild(backBtn);
    bc.appendChild(el('a', {{href: '?', text: '首页'}}));
    bc.appendChild(el('span', {{class: 'sep', text: '/'}}));
    bc.appendChild(el('span', {{text: '曲目详情'}}));
    m.appendChild(bc);

    // 浏览器标签页标题跟随曲目（SEO + 定位体验）
    document.title = String(t.n).slice(0, 60) + ' - 9GDJ DJ 索引';

    const wrap = el('div', {{class: 'detail-wrap'}});
    wrap.appendChild(el('div', {{class: 'detail-title', text: t.n}}));

    // 详情页：直接内嵌播放器（不显示播放按钮；进入即显示，点击 ▶ 播放）——位于 meta 上方
    if (typeof player !== 'undefined' && player) {{
      player.show(t.i, t.n, t.au || '', wrap, false);
    }}

    const meta = el('div', {{class: 'detail-meta'}});
    const fmtName = FORMAT_NAMES[t.f === 1 ? 1 : 0];
    const langName = LANG_NAMES[t.l === 0 ? 0 : 1];
    [['编号', String(t.i)], ['大小', t.s != null ? t.s + ' MiB' : '-'], ['入库时间', t.t || '-'], ['格式', fmtName], ['语言', langName]].forEach(([k, v]) => {{
      const cell = el('div', {{class: 'm'}});
      cell.appendChild(el('div', {{class: 'k', text: k}}));
      cell.appendChild(el('div', {{class: 'v', text: v}}));
      meta.appendChild(cell);
    }});
    // 下载格：语言后面，与 meta 卡片同高同宽
    const dlCell = el('div', {{class: 'm dl'}});
    dlCell.appendChild(el('a', {{href: buildDlUrl(t), class: 'track-download', text: '⬇ 下载', download: t.n}}));
    meta.appendChild(dlCell);
    wrap.appendChild(meta);

    // 来源站链接（meta 下方，居中）
    if (t.u) wrap.appendChild(el('a', {{href: t.u, target: '_blank', rel: 'noopener', class: 'src-link', text: '来源站页面 ↗'}}));
    m.appendChild(wrap);
    updateNav('home');
  }}

  // ── 导航高亮 ──
  function updateNav(active) {{
    document.querySelectorAll('header nav a').forEach(a => a.classList.remove('active'));
    const map = {{home: 'nav-home', all: 'nav-all', dates: 'nav-dates', single: 'nav-single', mashup: 'nav-mashup'}};
    const id = map[active];
    if (id) {{ const el = document.getElementById(id); if (el) el.classList.add('active'); }}
  }}

  // ── 路由 ──
  function route() {{
    const q = getQuery();
    if (q.id) {{
      if (typeof player !== 'undefined' && player) player.hide();
      renderDetail(q.id);
    }} else {{
      if (typeof player !== 'undefined' && player) player.hide();
      document.title = '9GDJ DJ 索引 — 单曲 / 串烧 / 中英文分类';
      if (q.view === 'dates' || q.date) {{
        if (q.date) renderList();
        else renderDates();
      }} else if (q.format || q.lang || q.q || q.view === 'all' || q.page) {{
        renderList();
      }} else {{
        renderHome();
      }}
    }}
  }}

  // ── 移动端：整卡点击进详情（≤620px；排除按钮/链接/选中文本）──
  document.addEventListener('click', function(e) {{
    // 进入详情前记住列表滚动位置（文件名点击 & 移动端整卡）
    const nameLink = e.target.closest('a.track-name');
    if (nameLink) sessionStorage.setItem('dj_list_scroll', String(window.scrollY || 0));
    if (window.innerWidth > 620) return;
    if (window.getSelection && window.getSelection().toString()) return;
    const tr = e.target.closest('.track-table tr');
    if (!tr) return;
    if (e.target.closest('a, button')) return;
    const link = tr.querySelector('a.track-name');
    if (link) {{ e.preventDefault(); location.href = link.getAttribute('href'); }}
  }});

  // ── PWA 安装引导（移动端；iOS 文字引导，Android 原生安装）──
  (function() {{
    // 已安装 / 已加入主屏幕运行 → 不再提示
    if (window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true) return;
    if (localStorage.getItem('dj_pwa_installed')) return;
    const iosSeen = localStorage.getItem('dj_pwa_ios_seen');
    if (iosSeen && Date.now() - Number(iosSeen) < 7 * 864e5) return;
    // 安装完成（Android）→ 永久记录，后续不再提示
    window.addEventListener('appinstalled', function() {{
      localStorage.setItem('dj_pwa_installed', '1');
    }});
    let deferredPrompt = null;
    const tipId = 'pwa-install-tip';
    function makeTip(text) {{
      const tip = el('div', {{id: tipId, class: 'pwa-tip'}});
      tip.appendChild(el('div', {{class: 'pwa-tip-text', text: text}}));
      return tip;
    }}
    window.addEventListener('beforeinstallprompt', function(e) {{
      e.preventDefault();
      deferredPrompt = e;
      if (document.getElementById(tipId)) return;
      const tip = makeTip('安装 9GDJ 到主屏幕，像 App 一样秒开听歌');
      const installBtn = el('button', {{type: 'button', class: 'pwa-tip-btn install', text: '安装'}});
      installBtn.onclick = function() {{ if (deferredPrompt) deferredPrompt.prompt(); tip.remove(); }};
      const closeBtn = el('button', {{type: 'button', class: 'pwa-tip-btn', text: '稍后'}});
      closeBtn.onclick = function() {{ tip.remove(); }};
      tip.appendChild(installBtn);
      tip.appendChild(closeBtn);
      document.body.appendChild(tip);
      setTimeout(function() {{ tip.classList.add('show'); }}, 800);
      // 2 秒自动消失
      setTimeout(function() {{ var t = document.getElementById(tipId); if (t) t.remove(); }}, 2000);
    }});
    if (/iphone|ipad|ipod/i.test(navigator.userAgent)) {{
      setTimeout(function() {{
        if (document.getElementById(tipId)) return;
        const tip = makeTip('点击 Safari 分享按钮 → 「添加到主屏幕」，即可像 App 一样使用');
        const okBtn = el('button', {{type: 'button', class: 'pwa-tip-btn', text: '知道了'}});
        okBtn.onclick = function() {{ localStorage.setItem('dj_pwa_ios_seen', String(Date.now())); tip.remove(); }};
        tip.appendChild(okBtn);
        document.body.appendChild(tip);
        setTimeout(function() {{ tip.classList.add('show'); }}, 100);
        // 2 秒自动消失
        setTimeout(function() {{ var t = document.getElementById(tipId); if (t) t.remove(); }}, 2000);
      }}, 4500);
    }}
  }})();

  // ── Toast ──
  function toast(msg) {{
    let t = document.getElementById('toast');
    if (!t) {{
      t = el('div', {{class: 'toast', id: 'toast'}});
      document.body.appendChild(t);
    }}
    t.innerHTML = '';
    t.appendChild(document.createTextNode(msg));
    t.classList.add('show');
    clearTimeout(t._tm);
    t._tm = setTimeout(() => t.classList.remove('show'), 3200);
  }}

  // ── 登录态（本地标记；官方页完成登录后确认）──
  // 部署配置：window.API_BASE 由 index.html 注入（空=同源本地；线上走主站同域 /api）
  let API = window.API_BASE || '';
  function getCid() {{
    let c = localStorage.getItem('panda_cid');
    if (!c) {{
      c = 'c' + Math.random().toString(36).slice(2) + Date.now().toString(36);
      localStorage.setItem('panda_cid', c);
    }}
    return c;
  }}
  // 从文件名启发式解析艺术家
  function parseArtist(name) {{
    let m = String(name || '').match(/^(.+?)\\s*[-–—~]\\s*(.+)$/);
    if (m) return m[1].trim();
    m = String(name || '').match(/^(.+?)[\\[【（(]\\s*(.+?)\\s*[\\]】）)]$/);
    if (m) return m[2].trim();
    return '';
  }}
  // 按分类推断流派
  function inferGenre(t) {{
    if (String(t.f) === '1') return 'Mashup / Non-Stop';
    if (String(t.l) === '0') return '华语舞曲';
    if (String(t.l) === '1') return 'Electronic / Remix';
    return 'Dance';
  }}
  // 下载链接（带 ID3 元数据参数：曲名/艺术家/流派）
  function buildDlUrl(t) {{
    const name = String(t.n || 'Track').replace(/\\.(mp3|wav|flac|m4a|ogg)$/i, '');
    const artist = parseArtist(name);
    const genre = inferGenre(t);
    return (window.API_BASE || '') + '/api/download/' + t.i + '?cid=' + getCid()
      + '&n=' + encodeURIComponent(name)
      + '&a=' + encodeURIComponent(artist)
      + '&g=' + encodeURIComponent(genre);
  }}
  function isAuthed() {{ return localStorage.getItem('panda_auth') === '1'; }}
  function setAuthed(v, name) {{
    if (v) {{
      localStorage.setItem('panda_auth', '1');
    }} else {{
      localStorage.removeItem('panda_auth');
    }}
    refreshAuthUI();
  }}
  function refreshAuthUI() {{
    // 昵称显示模块已移除（仅保留自动授权标识）
  }}

  // ── 搜索（输入实时搜索 + 300ms 防抖 + 清除按钮）──
  function setupSearch() {{
    const input = $('#search-input');
    const btn = $('#search-btn');
    const clear = $('#search-clear');
    const so = $('#search-open');
    let t = null;
    function closePanel() {{
      if (so) {{
        const sb = $('.search-box');
        if (sb) sb.classList.remove('show');
      }}
    }}
    if (so) so.onclick = function(e) {{
      e.stopPropagation();
      const sb = $('.search-box');
      if (sb) {{
        sb.classList.toggle('show');
        if (sb.classList.contains('show')) input.focus();
      }}
    }};
    document.addEventListener('click', function(e) {{
      const sb = $('.search-box');
      if (sb && sb.classList.contains('show') && !sb.contains(e.target) && !(so && so.contains(e.target))) sb.classList.remove('show');
    }});
    function syncClear() {{
      if (clear) clear.classList.toggle('show', input.value.length > 0);
    }}
    function doSearch() {{
      const val = input.value.trim();
      syncClear();
      closePanel();
      if (val) {{
        setQuery({{q: val, page: 1}});
        route();
      }}
    }}
    function onInput() {{
      syncClear();
      clearTimeout(t);
      t = setTimeout(function() {{
        const val = input.value.trim();
        const cur = new URLSearchParams(window.location.search).get('q') || '';
        if (val && val !== cur) doSearch();
      }}, 300);
    }}
    if (clear) clear.onclick = function() {{
      input.value = '';
      syncClear();
      input.focus();
      const cur = new URLSearchParams(window.location.search).get('q');
      if (cur) {{
        setQuery({{q: '', page: 1}});
        route();
      }}
    }};
    if (btn) btn.onclick = doSearch;
    input.addEventListener('input', onInput);
    input.addEventListener('keydown', e => {{
      if (e.key === 'Enter') {{ clearTimeout(t); doSearch(); }}
    }});
    syncClear();
  }}

  // ── 页内波纹播放器（科技风可视化；音频流对接音频接口，需登录）──
  const player = (function() {{
    const bar = el('div', {{class: 'player-bar', style: 'display:none;'}});
    // 左：播放控制 + 时间（仿 dj024 三段式）
    const left = el('div', {{class: 'player-left'}});
    const btnPlay = el('button', {{type: 'button', class: 'player-toggle', text: '▶', title: '播放 / 暂停'}});
    const timeEl = el('div', {{class: 'player-time', text: '0:00 / 0:00'}});
    left.appendChild(btnPlay);
    left.appendChild(timeEl);
    // 中：曲名/状态 + 波形进度
    const mid = el('div', {{class: 'player-mid'}});
    const nameEl = el('div', {{class: 'player-name', text: ''}});
    const statusEl = el('div', {{class: 'player-status'}});
    const info = el('div', {{class: 'player-info'}});
    info.appendChild(nameEl);
    info.appendChild(statusEl);
    mid.appendChild(info);
    const canvas = el('canvas', {{class: 'player-wave'}});
    canvas.width = 460;
    canvas.height = 48;
    const ctx = canvas.getContext('2d');
    mid.appendChild(canvas);
    // 右：音量 + 单曲循环 + 关闭
    const right = el('div', {{class: 'player-right'}});
    const muteBtn = el('button', {{type: 'button', class: 'player-btn', text: '🔊', title: '静音'}});
    const loopBtn = el('button', {{type: 'button', class: 'player-btn', text: '🔁', title: '单曲循环：关'}});
    const closeBtn = el('button', {{type: 'button', class: 'player-close', text: '×', title: '关闭播放器'}});
    right.appendChild(muteBtn);
    right.appendChild(loopBtn);
    right.appendChild(closeBtn);
    bar.appendChild(left);
    bar.appendChild(mid);
    bar.appendChild(right);
    document.body.appendChild(bar);

    const audio = new Audio();
    audio.preload = 'none';
    audio.controls = false;

    let trackId = null;
    let animId = null;
    let failed = false;
    let useDirect = false;
    let apiIdx = 0;
    function currentApi() {{
      return (window.API_CANDIDATES && window.API_CANDIDATES[apiIdx]) || API;
    }}

    function fmt(s) {{
      if (!isFinite(s) || s < 0) s = 0;
      return Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
    }}

    function draw() {{
      const W = canvas.width, H = canvas.height;
      ctx.clearRect(0, 0, W, H);
      const t = performance.now() / 1000;
      const bars = 52;
      const bw = W / bars;
      const playing = !audio.paused && !audio.ended && !failed && audio.readyState > 0;
      for (let i = 0; i < bars; i++) {{
        const phase = (i / bars) * Math.PI * 2 + t * (playing ? 7 : 2.2);
        const amp = playing ? 0.9 : 0.16;
        const h = (Math.sin(phase) * 0.5 + 0.5) * amp * H * 0.78 + (playing ? 5 : 2);
        const x = i * bw + bw * 0.18;
        const hue = ((i / bars) * 360 + t * 40) % 360;
        const grad = ctx.createLinearGradient(0, H / 2 - h, 0, H / 2 + h);
        grad.addColorStop(0, 'hsl(' + hue + ' 90% 65%)');
        grad.addColorStop(0.5, 'hsl(' + ((hue + 45) % 360) + ' 95% 55%)');
        grad.addColorStop(1, 'hsl(' + ((hue + 90) % 360) + ' 90% 60%)');
        ctx.fillStyle = grad;
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(x, H / 2 - h / 2, bw * 0.5, h, 3);
        else ctx.rect(x, H / 2 - h / 2, bw * 0.5, h);
        ctx.fill();
      }}
      const prog = audio.duration > 0 ? Math.min(1, audio.currentTime / audio.duration) : 0;
      if (prog < 1) {{
        ctx.fillStyle = 'rgba(8,12,24,0.55)';
        ctx.fillRect(prog * W, 0, W * (1 - prog), H);
      }}
      if (prog > 0) {{
        ctx.fillStyle = 'rgba(255,255,255,0.85)';
        ctx.fillRect(prog * W - 1.5, 0, 3, H);
      }}
      animId = requestAnimationFrame(draw);
    }}

    function stopAnim() {{
      if (animId) {{ cancelAnimationFrame(animId); animId = null; }}
    }}

    let loadTimer = null;
    function playUrl() {{
      // 每次加载前更新状态（首次点击播放时也适用）
      statusEl.textContent = '';
      statusEl.appendChild(document.createTextNode(useDirect ? '正在连接音频源…（来源站直连，无需登录）' : '正在连接音频源…（站内代理）'));
      const url = useDirect ? au : currentApi() + '/api/audio/' + trackId + '?cid=' + getCid();
      audio.src = url;
      audio.load();
      if (loadTimer) clearTimeout(loadTimer);
      loadTimer = setTimeout(function() {{
        if (audio.readyState < 2 && !failed) {{
          statusEl.textContent = '';
          statusEl.appendChild(document.createTextNode('音频源连接超时，请稍后重试。'));
          if (window.toast) toast('连接超时，请重试');
        }}
      }}, 20000);
      const p = audio.play();
      if (p && p.catch) p.catch(function() {{}});
    }}

    let inlineAnchor = null;
    function show(id, name, au, anchor, autoplay) {{
      trackId = id;
      failed = false;
      useDirect = !!(au && au.indexOf('http') === 0);
      apiIdx = 0;
      retried = false;
      nameEl.textContent = name;
      statusEl.textContent = '';
      if (autoplay === false) {{
        statusEl.appendChild(document.createTextNode('已就绪 · 点击 ▶ 开始试听'));
      }} else {{
        statusEl.appendChild(document.createTextNode(useDirect ? '正在连接音频源…（来源站直连，无需登录）' : '正在连接音频源…（站内代理）'));
      }}
      btnPlay.textContent = '▶';
      timeEl.textContent = '0:00 / 0:00';
      if (anchor) {{
        // 详情页内嵌模式：播放器直接显示在详情页内（不弹底部栏）
        inlineAnchor = anchor;
        bar.classList.add('player-inline');
        if (anchor.classList && anchor.classList.contains('detail-wrap')) {{
          // 详情页容器：播放器追加到详情信息之后
          anchor.appendChild(bar);
        }} else {{
          // 替换锚点元素（如按钮）
          anchor.style.display = 'none';
          if (anchor.parentNode) anchor.parentNode.insertBefore(bar, anchor);
        }}
      }} else {{
        // 列表模式：底部播放栏
        inlineAnchor = null;
        bar.classList.remove('player-inline');
        document.body.appendChild(bar);
      }}
      bar.style.display = 'flex';
      if (!animId) draw();
      if (autoplay !== false) playUrl();
    }}

    function hide() {{
      audio.pause();
      audio.removeAttribute('src');
      if (loadTimer) {{ clearTimeout(loadTimer); loadTimer = null; }}
      audio.load();
      stopAnim();
      if (inlineAnchor) {{
        // 从详情页容器移回 body 并恢复按钮
        try {{ bar.parentNode.removeChild(bar); }} catch (e) {{}}
        if (inlineAnchor.style) inlineAnchor.style.display = '';
        inlineAnchor = null;
      }}
      document.body.appendChild(bar);
      bar.classList.remove('player-inline');
      bar.style.display = 'none';
    }}

    function markFailed() {{
      failed = true;
      btnPlay.textContent = '▶';
      statusEl.textContent = '';
      if (useDirect) {{
        statusEl.appendChild(document.createTextNode('播放失败：音频源连接异常，请稍后重试。'));
      }} else {{
        statusEl.appendChild(document.createTextNode('播放失败：请确认已登录后再试。'));
      }}
    }}

    let muted = false;
    let loopOn = false;
    muteBtn.onclick = function() {{
      muted = !muted;
      audio.muted = muted;
      muteBtn.textContent = muted ? '🔇' : '🔊';
      muteBtn.title = muted ? '取消静音' : '静音';
    }};
    loopBtn.onclick = function() {{
      loopOn = !loopOn;
      audio.loop = loopOn;
      loopBtn.classList.toggle('on', loopOn);
      loopBtn.title = loopOn ? '单曲循环：开' : '单曲循环：关';
    }};
    closeBtn.onclick = hide;
    btnPlay.onclick = function() {{
      if (audio.paused) {{
        if (!audio.src) {{
          // 详情页"已就绪"模式：首次点击需先加载音频源再播放
          playUrl();
        }} else {{
          const p = audio.play();
          if (p && p.catch) p.catch(function() {{}});
        }}
      }} else audio.pause();
    }};
    audio.onplaying = function() {{
      failed = false;
      btnPlay.textContent = '⏸';
      statusEl.textContent = '';
      if (apiIdx > 0) toast('已切换至备用线路');
    }};
    audio.onpause = function() {{ btnPlay.textContent = '▶'; }};
    audio.onended = function() {{
      btnPlay.textContent = '▶';
    }};
    let retried = false;
    audio.onerror = function() {{
      if (!useDirect && window.API_CANDIDATES && apiIdx + 1 < window.API_CANDIDATES.length) {{
        apiIdx++;
        statusEl.textContent = '';
        statusEl.appendChild(document.createTextNode('正在切换备用线路…'));
        playUrl();
        return;
      }}
      if (!retried) {{
        retried = true;
        statusEl.textContent = '';
        statusEl.appendChild(document.createTextNode('线路波动，正在重试…'));
        toast('播放波动，正在重试…');
        setTimeout(function() {{
          playUrl();
        }}, 800);
        return;
      }}
      markFailed();
    }};
    audio.addEventListener('canplay', function() {{ if (loadTimer) {{ clearTimeout(loadTimer); loadTimer = null; }} }});
    audio.addEventListener('timeupdate', function() {{
      const d = isFinite(audio.duration) ? audio.duration : 0;
      timeEl.textContent = fmt(audio.currentTime) + ' / ' + fmt(d);
    }});
    canvas.addEventListener('click', function(e) {{
      if (!isFinite(audio.duration) || audio.duration <= 0) return;
      const rect = canvas.getBoundingClientRect();
      audio.currentTime = ((e.clientX - rect.left) / rect.width) * audio.duration;
    }});
    return {{show: show, hide: hide}};
  }})();

  // ── 注册/登录模态框（白牌） ──
  const auth = (function() {{
    const overlay = document.getElementById('auth-overlay');
    if (!overlay) return null;
    const tabs = overlay.querySelectorAll('.auth-tab');
    const formReg = document.getElementById('auth-form-register');
    const formLog = document.getElementById('auth-form-login');
    const titleEl = document.getElementById('auth-title');
    function switchTab(mode) {{
      tabs.forEach(t => t.classList.toggle('on', t.dataset.tab === mode));
      if (formReg) formReg.style.display = mode === 'register' ? '' : 'none';
      if (formLog) formLog.style.display = mode === 'login' ? '' : 'none';
      if (titleEl) titleEl.textContent = mode === 'register' ? '注册新账号' : '登录';
    }}
    function open(mode) {{
      switchTab(mode || 'register');
      overlay.classList.add('show');
    }}
    function close() {{ overlay.classList.remove('show'); }}
    function setNote(id, msg) {{ const n = document.getElementById(id); if (n) n.textContent = msg; }}
    function busy(btn, on) {{
      if (!btn) return;
      btn.disabled = on;
      btn.textContent = on ? '提交中…' : (btn.id === 'auth-submit-register' ? '注册' : '登录');
    }}
    async function submitRegister() {{
      const name = (document.getElementById('auth-name') || {{}}).value || '';
      const email = (document.getElementById('auth-email') || {{}}).value || '';
      const pass = (document.getElementById('auth-pass') || {{}}).value || '';
      const pass2 = (document.getElementById('auth-pass2') || {{}}).value || '';
      if (!name || !email || !pass || !pass2) {{ setNote('auth-note-register', '请填写完整信息。'); return; }}
      if (pass !== pass2) {{ setNote('auth-note-register', '两次输入的密码不一致。'); return; }}
      const btn = document.getElementById('auth-submit-register');
      busy(btn, true);
      try {{
        const r = await fetch(API + '/api/register?cid=' + getCid(), {{method: 'POST', headers: {{'Content-Type': 'application/json', 'X-Client-Id': getCid()}}, body: JSON.stringify({{name: name, email: email, password: pass}})}});
        const d = await r.json();
        if (d.ok) {{ setAuthed(true, d.name); close(); toast('注册成功，已自动登录。'); }}
        else setNote('auth-note-register', d.msg || '注册失败，请稍后重试。');
      }} catch (err) {{ setNote('auth-note-register', '网络异常，请稍后重试。'); }}
      busy(btn, false);
    }}
    async function submitLogin() {{
      const email = (document.getElementById('auth-login-email') || {{}}).value || '';
      const pass = (document.getElementById('auth-login-pass') || {{}}).value || '';
      if (!email || !pass) {{ setNote('auth-note-login', '请填写邮箱和密码。'); return; }}
      const btn = document.getElementById('auth-submit-login');
      busy(btn, true);
      try {{
        const r = await fetch(API + '/api/login?cid=' + getCid(), {{method: 'POST', headers: {{'Content-Type': 'application/json', 'X-Client-Id': getCid()}}, body: JSON.stringify({{email: email, password: pass}})}});
        const d = await r.json();
        if (d.ok) {{ setAuthed(true, d.name); close(); toast('登录成功。'); }}
        else setNote('auth-note-login', d.msg || '登录失败，请稍后重试。');
      }} catch (err) {{ setNote('auth-note-login', '网络异常，请稍后重试。'); }}
      busy(btn, false);
    }}
    tabs.forEach(t => t.onclick = () => switchTab(t.dataset.tab));
    const closeBtn = document.getElementById('auth-close');
    if (closeBtn) closeBtn.onclick = close;
    overlay.addEventListener('click', e => {{ if (e.target === overlay) close(); }});
    document.addEventListener('keydown', e => {{ if (e.key === 'Escape') close(); }});
    const sr = document.getElementById('auth-submit-register');
    const sl = document.getElementById('auth-submit-login');
    if (sr) sr.onclick = submitRegister;
    if (sl) sl.onclick = submitLogin;
    return {{open: open, close: close}};
  }})();

  // 页头注册/登录入口
  document.addEventListener('click', function(e) {{
    const b = e.target.closest ? e.target.closest('.auth-entry') : null;
    if (b && auth) {{
      e.preventDefault();
      if (b.id === 'auth-login' && isAuthed()) {{
        try {{ fetch(API + '/api/logout?cid=' + getCid()); }} catch (e) {{}}
        setAuthed(false);
        toast('已退出登录。');
        return;
      }}
      auth.open(b.id === 'auth-login' ? 'login' : 'register');
    }}
  }});

  // 文件名点击：未登录不可进入详情（站内底层页）
  document.addEventListener('click', function(e) {{
    const a = e.target.closest ? e.target.closest('a.track-name') : null;
    if (a) {{
      if (!isAuthed()) {{
        e.preventDefault();
        if (auth) {{
          auth.open('login');
          const note = document.getElementById('auth-note-login');
          if (note) note.textContent = '登录后即可查看曲目详情与完整播放。';
        }}
        toast('登录后可查看曲目详情。');
      }} else {{
        e.preventDefault();
        setQuery({{id: a.dataset.id}});
        route();
        window.scrollTo({{top: 0, behavior: 'smooth'}});
      }}
    }}
  }});

  // 试听按钮事件委托（覆盖 JS 渲染行与首页预渲染行；单曲播放）
  document.addEventListener('click', function(e) {{
    const btn = e.target.closest ? e.target.closest('.act-listen') : null;
    if (btn) {{
      e.preventDefault();
      document.querySelectorAll('.track-table tr.playing').forEach(function (r) {{ r.classList.remove('playing'); }});
      const tr = btn.closest ? btn.closest('tr') : null;
      if (tr) tr.classList.add('playing');
      player.show(btn.dataset.id, btn.dataset.name, btn.dataset.au);
    }}
  }});

  // 下载按钮：未登录拦截 + 下载反馈
  document.addEventListener('click', function(e) {{
    const a = e.target.closest ? e.target.closest('a.act-download, a.track-download') : null;
    if (a) {{
      if (!isAuthed()) {{
        e.preventDefault();
        if (auth) auth.open('login');
        toast('登录后可下载曲目。');
      }} else {{
        toast('正在准备下载…');
      }}
    }}
  }});

  // ── 初始化 ──
  window.addEventListener('DOMContentLoaded', async () => {{
    // API 已同域化：统一走主站 9gdj.com/api（CF Worker 路由代理）
    if (window.resolveApi) {{ await window.resolveApi(); API = window.API_BASE; }}
    setupSearch();
    refreshAuthUI();
    // 校验后台会话（服务重启后自动登出）
    fetch(API + '/api/session?cid=' + getCid()).then(r => r.json()).then(d => {{ setAuthed(!!d.ok, d.name); }}).catch(() => {{}});
    const ok = await loadData();
    if (ok) {{
      route();
      window.addEventListener('popstate', route);
    }}
  }});
}})();
"""


def generate_html(stats, latest_tracks):
    """生成 index.html，首页最新曲目内嵌以加快首屏。"""
    latest_rows = ""
    for t in latest_tracks:
        fmt_cls = "tag-mashup" if t.get("format") == "mashup" else "tag-single"
        fmt_name = "串烧" if t.get("format") == "mashup" else "单曲"
        lang_map = {"zh": ("tag-zh", "中文"), "en": ("tag-en", "英文")}
        lang_cls, lang_name = lang_map.get(t.get("language"), ("tag-en", "英文"))
        size_str = f'{t["size_mib"]} MiB' if t.get("size_mib") is not None else "-"
        name_attr = html.escape(t['filename'], quote=True)
        au_attr = html.escape(t.get("audio_url") or "", quote=True)
        latest_rows += f"""                <tr>
                    <td class="col-id">{t['id']}</td>
                    <td><a href="?id={t['id']}" class="track-name">{t['filename']}</a></td>
                    <td class="col-size">{size_str}</td>
                    <td class="col-time">{t.get('time','')}</td>
                    <td class="col-tags"><span class="tag {fmt_cls}">{fmt_name}</span><span class="tag {lang_cls}">{lang_name}</span></td>
                    <td class="col-actions"><button type="button" class="act-btn act-listen" data-id="{t['id']}" data-name="{name_attr}" data-au="{au_attr}">试听</button><a href="javascript:;" onclick="location.href=buildDlUrl({{i:'{t['id']}',n:this.dataset.name,f:this.dataset.f,l:this.dataset.l}})" download="{name_attr}" data-name="{name_attr}" data-f="{'1' if t.get('format')=='mashup' else '0'}" data-l="{'0' if t.get('language')=='zh' else ('1' if t.get('language')=='en' else '2')}" class="act-btn act-download">下载</a></td>
                </tr>
"""

    latest_min = []
    for t in latest_tracks:
        latest_min.append({
            "i": t["id"],
            "n": t["filename"],
            "s": t.get("size_mib"),
            "t": t.get("time", ""),
            "f": 1 if t.get("format") == "mashup" else 0,
            "l": {"zh": 0, "en": 1}.get(t.get("language"), 2),
            "u": t.get("source_url", ""),
        })
    latest_min_json = json.dumps(latest_min, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>9GDJ DJ 索引 — 单曲 / 串烧 / 中英文分类</title>
    <meta name="description" content="互联网公开曲目元数据索引站，按单曲/串烧、中文/英文分类，支持搜索、日期归档、在线试听与下载。仅元数据索引，不存储音频文件。">
    <meta name="robots" content="index, follow">
    <link rel="canonical" href="https://9gdj.com/9gdj-dj-index/">
    <meta property="og:type" content="website">
    <meta property="og:site_name" content="9GDJ DJ 索引">
    <meta property="og:title" content="9GDJ DJ 索引 — 单曲 / 串烧 / 中英文分类">
    <meta property="og:description" content="互联网公开曲目元数据索引站，按单曲/串烧、中文/英文分类，支持搜索、日期归档、在线试听与下载。仅元数据索引，不存储音频文件。">
    <meta property="og:url" content="https://9gdj.com/9gdj-dj-index/">
    <meta property="og:image" content="https://9gdj.com/9gdj-dj-index/assets/icon-512.png">
    <meta name="twitter:card" content="summary">
    <meta name="twitter:title" content="9GDJ DJ 索引">
    <meta name="twitter:description" content="互联网公开曲目元数据索引站，按单曲/串烧、中文/英文分类，支持搜索、日期归档、在线试听与下载。">
    <meta name="theme-color" content="#0a0f1e">
    <link rel="preconnect" href="https://9gdj.com" crossorigin>
    <link rel="manifest" href="./manifest.webmanifest">
    <link rel="apple-touch-icon" href="./assets/icon-192.png">
    <link rel="stylesheet" href="assets/style.css?v={BUILD_VER}">
</head>
<body>
    <script>
        // 同域 API：走主站 9gdj.com/api（CF Worker 路由代理），不暴露独立 API 域名；本地同源模式保持空
        window.API_CANDIDATES = ['https://9gdj.com'];
        window.API_BASE = (location.hostname === 'localhost' || location.hostname === '127.0.0.1') ? '' : window.API_CANDIDATES[0];
        window.resolveApi = async function () {{
          if (location.hostname === 'localhost' || location.hostname === '127.0.0.1') {{ window.API_BASE = ''; return ''; }}
          try {{
            const rs = await Promise.all(window.API_CANDIDATES.map(function (b) {{
              return fetch(b + '/api/health', {{ cache: 'no-store', signal: AbortSignal.timeout(4000) }})
                .then(function (r) {{ return {{ b: b, ok: r.ok, ms: performance.now() }}; }})
                .catch(function () {{ return {{ b: b, ok: false, ms: 1e9 }}; }});
            }}));
            const ok = rs.filter(function (x) {{ return x.ok; }}).sort(function (a, b) {{ return a.ms - b.ms; }});
            if (ok.length) window.API_BASE = ok[0].b;
          }} catch (e) {{}}
          return window.API_BASE;
        }};
    </script>
    <script>window.__LATEST__ = {latest_min_json};</script>
    <header>
        <div class="header-inner">
            <div class="logo">
                <svg class="logo-ico" width="26" height="26" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                    <defs><linearGradient id="lg9" x1="0" y1="0" x2="24" y2="24"><stop offset="0" stop-color="#4fd1c5"/><stop offset="1" stop-color="#8b5cf6"/></linearGradient></defs>
                    <path d="M3.5 12.5a8.5 8.5 0 0 1 17 0" stroke="url(#lg9)" stroke-width="2" stroke-linecap="round"/>
                    <path d="M3 13v1.6a2 2 0 0 0 4 0V13a2 2 0 0 0-4 0z" fill="url(#lg9)"/>
                    <path d="M17 13v1.6a2 2 0 0 0 4 0V13a2 2 0 0 0-4 0z" fill="url(#lg9)"/>
                    <path d="M12 3.2v5.6" stroke="url(#lg9)" stroke-width="2" stroke-linecap="round"/>
                </svg>
                <span class="logo-text">9GDJ Index</span> <span>曲目元数据索引</span>
            </div>
            <nav>
                <a href="?" id="nav-home">首页</a>
                <a href="?view=all" id="nav-all"><span class="nfull">全部曲目</span><span class="nshort">全部</span></a>
                <a href="?view=dates" id="nav-dates"><span class="nfull">日期归档</span><span class="nshort">归档</span></a>
                <a href="?format=single" id="nav-single">单曲</a>
                <a href="?format=mashup" id="nav-mashup">串烧</a>
            </nav>
            <button type="button" id="search-open" aria-label="搜索"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg><span>搜索</span></button>
            <div class="search-box">
                <span class="search-icon" aria-hidden="true"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg></span>
                <input type="text" id="search-input" placeholder="搜索曲目名...">
                <button type="button" id="search-clear" class="search-clear" aria-label="清空搜索" title="清空搜索">×</button>
            </div>
            <nav style="gap:2px;">
                <span class="auth-entry" style="color:#7cf59c;font-weight:600;" id="auth-auto">🔓 自动授权已开启</span>
            </nav>
        </div>
    </header>
    <main id="main">
        <div class="loading"><div class="spinner"></div>正在加载曲目数据...</div>
    </main>
    <footer>
        <p>数据来源：互联网 公开列表 | 仅元数据索引，不存储音频文件 | 共 {stats['total']:,} 首曲目</p>
        <p>打开即可试听、下载（系统自动授权，无需注册登录）</p>
        <p>生成时间：{stats.get('generated_at', '')[:19].replace('T', ' ')} | 分类阈值：≥{stats.get('size_threshold_mib', 100)} MiB 即为串烧</p>
    </footer>
    <script>
        // PWA：仅 https 或 localhost 注册 Service Worker
        if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost')) {{
            navigator.serviceWorker.register('./sw.js').catch(function () {{}});
        }}
    </script>
    <script src="assets/app.js"></script>
</body>
</html>
"""


def apply_js_patches(js):
    """对生成的 app.js 追加本地增强：分页 API 分流 + 注册/登录按钮绑定 + 昵称显示（普通字符串，无 f-string 转义）"""
    # 1) LOCAL_MODE 常量
    a1 = "  let ALL_TRACKS = null;"
    n1 = "  let ALL_TRACKS = null;\n  const LOCAL_MODE = (window.API_BASE === '');"
    if js.count(a1) == 1:
        js = js.replace(a1, n1)
    # 2) ensureTracks 已内建 LOCAL_MODE 短路与分片逻辑（模板内实现），无需补丁
    # 3) findTrackById 本地分支
    a3 = "  function findTrackById(id) {\n    if (ALL_TRACKS) {"
    n3 = ("  function findTrackById(id) {\n"
          "    if (LOCAL_MODE) {\n"
          "      return fetch(API + '/api/track?id=' + id).then(r => r.json()).then(d => d.ok ? d.track : null).catch(function() { return null; });\n"
          "    }\n"
          "    if (ALL_TRACKS) {")
    if js.count(a3) == 1:
        js = js.replace(a3, n3)
    # 4) renderList 本地分页分支
    a4 = "    // 过滤（format/lang 视图用分片数据，其余用全量）\n    let result = ALL_TRACKS || SPLIT_CACHE[splitFile] || [];"
    blk4 = ("    // 本地模式：列表/搜索/日期走 server 分页 API（避免加载 17MB 全量）\n"
            "    if (LOCAL_MODE) {\n"
            "      const params = new URLSearchParams();\n"
            "      if (q.format) params.set('format', q.format);\n"
            "      if (q.lang) params.set('lang', q.lang);\n"
            "      if (q.date) params.set('date', q.date);\n"
            "      if (q.q) params.set('q', q.q);\n"
            "      const page = parseInt(q.page) || 1;\n"
            "      params.set('page', page);\n"
            "      params.set('per', PAGE_SIZE);\n"
            "      try {\n"
            "        const d = await fetch(API + '/api/tracks?' + params.toString()).then(r => r.json());\n"
            "        if (!d.ok) throw new Error(d.msg || 'load failed');\n"
            "        filtered = d.tracks;\n"
            "        const bar = el('div', {class: 'filter-bar'});\n"
            "        const fmtSel = el('select');\n"
            "        [['', '全部格式'], ['single', '单曲'], ['mashup', '串烧']].forEach(function(vl) {\n"
            "          const o = el('option', {value: vl[0], text: vl[1]});\n"
            "          if (q.format === vl[0]) o.selected = true;\n"
            "          fmtSel.appendChild(o);\n"
            "        });\n"
            "        fmtSel.onchange = function() { const nq = getQuery(); nq.format = fmtSel.value; if (!nq.format) delete nq.format; nq.page = 1; setQuery(nq); renderList(); };\n"
            "        bar.appendChild(fmtSel);\n"
            "        const langSel = el('select');\n"
            "        [['', '全部语言'], ['zh', '中文'], ['en', '英文']].forEach(function(vl) {\n"
            "          const o = el('option', {value: vl[0], text: vl[1]});\n"
            "          if (q.lang === vl[0]) o.selected = true;\n"
            "          langSel.appendChild(o);\n"
            "        });\n"
            "        langSel.onchange = function() { const nq = getQuery(); nq.lang = langSel.value; if (!nq.lang) delete nq.lang; nq.page = 1; setQuery(nq); renderList(); };\n"
            "        bar.appendChild(langSel);\n"
            "        bar.appendChild(el('span', {class: 'result-count', text: '共 ' + d.total.toLocaleString() + ' 条'}));\n"
            "        m.appendChild(bar);\n"
            "        renderTrackTable(d.tracks, m);\n"
            "        renderPagination(d.total, page, m, function(p) {\n"
            "          const nq = getQuery(); nq.page = p; setQuery(nq); renderList();\n"
            "          window.scrollTo({top: 0, behavior: 'smooth'});\n"
            "        });\n"
            "        updateNav(q.format === 'mashup' ? 'mashup' : q.format === 'single' ? 'single' : (q.q || q.date ? 'list' : 'all'));\n"
            "        const savedScroll = sessionStorage.getItem('dj_list_scroll');\n"
            "        if (savedScroll) {\n"
            "          sessionStorage.removeItem('dj_list_scroll');\n"
            "          setTimeout(function() { window.scrollTo(0, parseInt(savedScroll) || 0); }, 60);\n"
            "        }\n"
            "        return;\n"
            "      } catch (e) { showLoading('数据加载失败: ' + e.message); return; }\n"
            "    }\n"
            "\n"
            "    // 过滤（format/lang 视图用分片数据，其余用全量）\n"
            "    let result = ALL_TRACKS || SPLIT_CACHE[splitFile] || [];")
    if js.count(a4) == 1:
        js = js.replace(a4, blk4)
    # 5) refreshAuthUI 补全（显示昵称）
    a5 = "  function refreshAuthUI() {\n    // 昵称显示模块已移除（仅保留自动授权标识）\n  }"
    n5 = ("  function refreshAuthUI() {\n"
          "    const autoEl = document.getElementById('auth-auto');\n"
          "    const userEl = document.getElementById('auth-user');\n"
          "    const openBtn = document.getElementById('auth-open');\n"
          "    const logoutBtn = document.getElementById('auth-logout');\n"
          "    if (!autoEl) return;\n"
          "    const showAuto = function(txt) {\n"
          "      autoEl.style.display = 'inline';\n"
          "      if (userEl) userEl.style.display = 'none';\n"
          "      if (openBtn) openBtn.style.display = 'inline-block';\n"
          "      if (logoutBtn) logoutBtn.style.display = 'none';\n"
          "    };\n"
          "    const showUser = function(name) {\n"
          "      autoEl.style.display = 'none';\n"
          "      if (userEl) { userEl.style.display = 'inline'; userEl.textContent = '👤 ' + name; }\n"
          "      if (openBtn) openBtn.style.display = 'none';\n"
          "      if (logoutBtn) logoutBtn.style.display = 'inline-block';\n"
          "    };\n"
          "    fetch(API + '/api/session?cid=' + getCid()).then(function(r) { return r.json(); }).then(function(d) {\n"
          "      if (d && d.ok && d.name && !d.auto) showUser(d.name);\n"
          "      else showAuto('🔓 自动授权已开启');\n"
          "    }).catch(function() { showAuto('🔓 自动授权已开启'); });\n"
          "  }")
    if js.count(a5) == 1:
        js = js.replace(a5, n5)
    # 6) 导航栏登录/登出按钮绑定（插在 .auth-entry 绑定块前）
    a6 = "  // 页头注册/登录入口"
    n6 = ("  // 导航栏登录/登出按钮\n"
          "  const authOpenBtn = document.getElementById('auth-open');\n"
          "  if (authOpenBtn) authOpenBtn.onclick = function() { if (auth) auth.open('login'); };\n"
          "  const authLogoutBtn = document.getElementById('auth-logout');\n"
          "  if (authLogoutBtn) authLogoutBtn.onclick = function() {\n"
          "    try { fetch(API + '/api/logout?cid=' + getCid()); } catch (e) {}\n"
          "    setAuthed(false);\n"
          "    toast('已退出登录。');\n"
          "  };\n"
          "  // 页头注册/登录入口")
    if js.count(a6) == 1:
        js = js.replace(a6, n6)

    # 7) 源站状态闸门：源站故障时只保试听，注册与下载自动收口，恢复后自动还原
    gate = """
  let SRC_PRIMARY = true;
  function applySourceMode() {
    document.body.classList.toggle('src-down', !SRC_PRIMARY);
    let bar = document.getElementById('src-mode-bar');
    if (!SRC_PRIMARY) {
      if (!bar) {
        bar = document.createElement('div');
        bar.id = 'src-mode-bar';
        bar.setAttribute('role', 'status');
        bar.textContent = '源站维护中：试听正常，登录注册与下载暂停';
        bar.style.cssText = 'position:sticky;top:0;z-index:99;padding:10px 16px;background:#7a2f12;color:#fff;font-size:13px;text-align:center;letter-spacing:.2px;';
        document.body.insertBefore(bar, document.body.firstChild);
      }
    } else if (bar) {
      bar.remove();
    }
    const regTab = document.querySelector('.auth-tab[data-tab="register"]');
    if (regTab) regTab.style.display = SRC_PRIMARY ? '' : 'none';
    const note = document.getElementById('auth-src-note');
    if (!SRC_PRIMARY) {
      if (!note) {
        const host = document.getElementById('auth-form-login');
        if (host && host.parentNode) {
          const n = document.createElement('p');
          n.id = 'auth-src-note';
          n.textContent = '源站维护中，登录与注册暂停；试听不受影响。';
          n.style.cssText = 'margin:10px 0 0;font-size:12px;color:#b45309;text-align:center;';
          host.parentNode.insertBefore(n, host.nextSibling);
        }
      }
    } else if (note) {
      note.remove();
    }
  }
  async function refreshSourceMode() {
    try {
      const r = await fetch(API + '/api/health', {cache: 'no-store'});
      const d = await r.json();
      if (d && typeof d.primary === 'boolean') {
        SRC_PRIMARY = d.primary;
        applySourceMode();
      }
    } catch (e) {}
  }
  // PWA：新版 Service Worker 接管后自动刷新一次，避免长期停留在缓存旧版
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.addEventListener('controllerchange', function() {
      if (sessionStorage.getItem('sw_reloaded') === '1') return;
      sessionStorage.setItem('sw_reloaded', '1');
      location.reload();
    });
    setTimeout(function() { sessionStorage.removeItem('sw_reloaded'); }, 8000);
  }"""
    a7 = "  let API = window.API_BASE || '';"
    if js.count(a7) == 1:
        js = js.replace(a7, a7 + "\n" + gate)
    # 8) 故障期注册入口收口到登录
    a8 = "      switchTab(mode || 'register');"
    n8 = ("      if (!SRC_PRIMARY && (!mode || mode === 'register')) { applySourceMode(); switchTab('login'); }\n"
          "      else switchTab(mode || 'register');")
    if js.count(a8) == 1:
        js = js.replace(a8, n8)
    # 9) 下载按钮：故障期直接拦截（优先于登录判断）
    a9 = ("    if (a) {\n"
          "      if (!isAuthed()) {\n"
          "        e.preventDefault();\n"
          "        if (auth) auth.open('login');")
    n9 = ("    if (a) {\n"
          "      if (!SRC_PRIMARY) {\n"
          "        e.preventDefault();\n"
          "        toast('源站维护中，下载暂停；试听不受影响。');\n"
          "      } else if (!isAuthed()) {\n"
          "        e.preventDefault();\n"
          "        if (auth) auth.open('login');")
    if js.count(a9) == 1:
        js = js.replace(a9, n9)
    # 10) 初始化时拉取源站状态并轮询
    a10 = "    if (window.resolveApi) { await window.resolveApi(); API = window.API_BASE; }"
    if js.count(a10) == 1:
        js = js.replace(a10, a10 + "\n    refreshSourceMode();\n    setInterval(refreshSourceMode, 60000);")
    return js


def apply_html_patches(html):
    """对生成的 index.html 追加本地增强：登录/注册按钮 + 昵称显示 + 白牌模态框（普通字符串）"""
    # 1) 导航区加登录/注册、昵称、登出
    a1 = ("<nav style=\"gap:2px;\">\n"
          "                <span class=\"auth-entry\" style=\"color:#7cf59c;font-weight:600;\" id=\"auth-auto\">🔓 自动授权已开启</span>\n"
          "            </nav>")
    n1 = ("<nav style=\"gap:4px;align-items:center;flex-wrap:wrap;\">\n"
          "                <span id=\"auth-auto\" style=\"display:inline-block;background:linear-gradient(135deg,rgba(46,204,113,.18),rgba(0,191,255,.14));border:1px solid rgba(46,204,113,.45);color:#7cf59c;font-weight:600;border-radius:999px;padding:3px 12px;font-size:0.72rem;letter-spacing:.02em;\"><span class=\"afull\">🔓 自动授权已开启</span><span class=\"ashort\">🔓</span></span>\n"
          "                <span id=\"auth-user\" style=\"display:none;background:linear-gradient(135deg,rgba(255,215,94,.18),rgba(255,170,60,.14));border:1px solid rgba(255,215,94,.5);color:#ffd75e;font-weight:700;border-radius:999px;padding:3px 12px;font-size:0.72rem;\"></span>\n"
          "                <button type=\"button\" id=\"auth-open\" aria-label=\"登录 / 注册\" style=\"display:inline-flex;align-items:center;gap:6px;background:linear-gradient(135deg,#7c3aed,#06b6d4);border:none;color:#fff;border-radius:999px;padding:5px 13px;font-size:0.74rem;font-weight:600;cursor:pointer;box-shadow:0 0 14px rgba(124,58,237,.35);transition:transform .15s,box-shadow .15s;\"><svg width=\"13\" height=\"13\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.4\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"8\" r=\"4\"/><path d=\"M4 21c0-4 3.6-6 8-6s8 2 8 6\"/></svg><span class=\"afull\">登录 / 注册</span></button>\n"
          "                <button type=\"button\" id=\"auth-logout\" style=\"background:rgba(255,255,255,.06);border:1px solid rgba(255,120,120,.4);color:#ff9d9d;border-radius:999px;padding:4px 12px;font-size:0.72rem;cursor:pointer;display:none;\">退出</button>\n"
          "            </nav>")
    if html.count(a1) == 1:
        html = html.replace(a1, n1)
    # 2) script src 版本号
    a2 = "<script src=\"assets/app.js\"></script>"
    n2 = "<script src=\"assets/app.js?v=" + BUILD_VER + "\"></script>"
    if html.count(a2) == 1:
        html = html.replace(a2, n2)
    # 3) footer 文案
    a3 = "打开即可试听、下载（系统自动授权，无需注册登录）"
    n3 = "打开即可试听、下载（系统自动授权已开启；也可自行注册/登录）"
    if html.count(a3) == 1:
        html = html.replace(a3, n3)
    # 4) body 末尾加白牌模态框
    a4 = "</footer>"
    n4 = ("</footer>\n"
          "    <div id=\"auth-overlay\" class=\"auth-overlay\">\n"
          "        <div class=\"auth-modal\">\n"
          "            <div class=\"auth-head\">\n"
          "                <span class=\"t\" id=\"auth-title\">登录</span>\n"
          "                <button type=\"button\" class=\"auth-close\" id=\"auth-close\" aria-label=\"关闭\">×</button>\n"
          "            </div>\n"
          "            <div class=\"auth-tabs\">\n"
          "                <button type=\"button\" class=\"auth-tab on\" data-tab=\"login\">登录</button>\n"
          "                <button type=\"button\" class=\"auth-tab\" data-tab=\"register\">注册</button>\n"
          "            </div>\n"
          "            <div class=\"auth-body\">\n"
          "                <form id=\"auth-form-login\" onsubmit=\"return false;\">\n"
          "                    <div class=\"auth-field\"><label>邮箱</label><input type=\"email\" id=\"auth-login-email\" placeholder=\"you@example.com\" autocomplete=\"email\"></div>\n"
          "                    <div class=\"auth-field\"><label>密码</label><input type=\"password\" id=\"auth-login-pass\" placeholder=\"••••••\" autocomplete=\"current-password\"></div>\n"
          "                    <button type=\"submit\" class=\"auth-submit\" id=\"auth-submit-login\">登录</button>\n"
          "                    <div class=\"auth-note\" id=\"auth-note-login\"></div>\n"
          "                </form>\n"
          "                <form id=\"auth-form-register\" style=\"display:none;\" onsubmit=\"return false;\">\n"
          "                    <div class=\"auth-field\"><label>昵称</label><input type=\"text\" id=\"auth-name\" placeholder=\"你的昵称\" autocomplete=\"nickname\"></div>\n"
          "                    <div class=\"auth-field\"><label>邮箱</label><input type=\"email\" id=\"auth-email\" placeholder=\"you@example.com\" autocomplete=\"email\"></div>\n"
          "                    <div class=\"auth-field\"><label>密码</label><input type=\"password\" id=\"auth-pass\" placeholder=\"至少 6 位\" autocomplete=\"new-password\"></div>\n"
          "                    <div class=\"auth-field\"><label>确认密码</label><input type=\"password\" id=\"auth-pass2\" placeholder=\"再次输入\" autocomplete=\"new-password\"></div>\n"
          "                    <button type=\"submit\" class=\"auth-submit\" id=\"auth-submit-register\">注册</button>\n"
          "                    <div class=\"auth-note\" id=\"auth-note-register\"></div>\n"
          "                </form>\n"
          "            </div>\n"
          "        </div>\n"
          "    </div>")
    if html.count(a4) == 1:
        html = html.replace(a4, n4, 1)
    return html



def main():
    print("加载分类数据...")
    tracks, stats = load_data()
    print(f"  {len(tracks)} 条曲目")

    # 清理并创建站点目录
    if os.path.exists(SITE_DIR):
        shutil.rmtree(SITE_DIR)
    os.makedirs(os.path.join(SITE_DIR, "assets"), exist_ok=True)
    os.makedirs(os.path.join(SITE_DIR, "data"), exist_ok=True)

    # 1. 精简曲目数据（全量 + 按格式分片，前端列表按需加载）
    print("生成精简曲目数据...")
    minimal = build_minimal_tracks(tracks)
    with open(os.path.join(SITE_DIR, "data", "tracks.json"), "w", encoding="utf-8") as f:
        json.dump(minimal, f, ensure_ascii=False, separators=(",", ":"))
    tracks_size = os.path.getsize(os.path.join(SITE_DIR, "data", "tracks.json"))
    print(f"  tracks.json: {tracks_size / 1024 / 1024:.1f} MB")
    single = [t for t in minimal if t["f"] == 0]
    mashup = [t for t in minimal if t["f"] == 1]

    def strip_u(arr):
        # 分片剔除来源链接 u（详情页才需要；全量 tracks.json 保留）
        return [{k: v for k, v in t.items() if k != "u"} for t in arr]

    split_specs = [
        ("single", strip_u(single), None),
        ("single-zh", strip_u([t for t in single if t["l"] == 0]), None),
        ("single-en", strip_u([t for t in single if t["l"] == 1]), None),
        ("mashup", strip_u(mashup), None),
    ]
    for fmt_name, arr, _ in split_specs:
        with open(os.path.join(SITE_DIR, "data", f"tracks-{fmt_name}.json"), "w", encoding="utf-8") as f:
            json.dump(arr, f, ensure_ascii=False, separators=(",", ":"))
        sz = os.path.getsize(os.path.join(SITE_DIR, "data", f"tracks-{fmt_name}.json")) / 1024 / 1024
        print(f"  tracks-{fmt_name}.json: {sz:.1f} MB ({len(arr):,} 条)")

    # 最近 30 天轻量数据（列表首屏秒开；历史/搜索按需拉全量）
    recent = []
    now_dt = datetime.now(BEIJING_TZ).date()   # 按北京时间自然日对齐 30 天窗口
    for t in minimal:
        d = t.get("d") or ""
        if d:
            try:
                if (now_dt - datetime.strptime(d, "%Y-%m-%d").date()).days <= 30:
                    recent.append(t)
            except ValueError:
                pass
    with open(os.path.join(SITE_DIR, "data", "tracks-recent.json"), "w", encoding="utf-8") as f:
        json.dump(recent, f, ensure_ascii=False, separators=(",", ":"))
    sz = os.path.getsize(os.path.join(SITE_DIR, "data", "tracks-recent.json")) / 1024
    print(f"  tracks-recent.json: {sz:.0f} KB ({len(recent):,} 条)")

    # 2. 统计数据
    with open(os.path.join(SITE_DIR, "data", "stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, separators=(",", ":"))

    # 3. 日期列表
    dates = build_dates_list(tracks)
    with open(os.path.join(SITE_DIR, "data", "dates.json"), "w", encoding="utf-8") as f:
        json.dump(dates, f, ensure_ascii=False, separators=(",", ":"))
    print(f"  日期归档: {len(dates)} 天")

    # 4. CSS
    with open(os.path.join(SITE_DIR, "assets", "style.css"), "w", encoding="utf-8") as f:
        f.write(generate_css())

    # 5. JS
    with open(os.path.join(SITE_DIR, "assets", "app.js"), "w", encoding="utf-8") as f:
        f.write(apply_js_patches(generate_js(len(tracks), PAGE_SIZE, LATEST_ON_HOME)))

    # 6. HTML
    latest = tracks[:LATEST_ON_HOME]
    with open(os.path.join(SITE_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(apply_html_patches(generate_html(stats, latest)))

    # 7. PWA 资源（manifest / sw / 图标，来自 pwa-assets/）
    pwa_src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pwa-assets")
    if os.path.isdir(pwa_src):
        for fn in ("manifest.webmanifest", "sw.js"):
            s = os.path.join(pwa_src, fn)
            if os.path.isfile(s):
                if fn == "sw.js":
                    # SW 缓存版本动态化：每次构建换缓存名，确保线上用户拿到最新静态资源
                    tpl = open(s, encoding="utf-8").read()
                    ver = datetime.now(BEIJING_TZ).strftime('%Y%m%d%H%M%S')
                    tpl = tpl.replace("const CACHE = '9gdj-v1';", "const CACHE = '9gdj-v" + ver + "';")
                    with open(os.path.join(SITE_DIR, fn), "w", encoding="utf-8") as f:
                        f.write(tpl)
                else:
                    shutil.copyfile(s, os.path.join(SITE_DIR, fn))
        for fn in ("icon-192.png", "icon-512.png"):
            s = os.path.join(pwa_src, fn)
            if os.path.isfile(s):
                shutil.copyfile(s, os.path.join(SITE_DIR, "assets", fn))
        print("  PWA: manifest / sw / icons 已复制")
    else:
        print("  PWA: pwa-assets 目录不存在，跳过")

    # 8. sitemap.xml（首页/分类/日期归档/最新曲目详情）
    base = "https://9gdj.com/9gdj-dj-index/"
    sitemap_urls = [base]
    for q in ("?view=all", "?format=single", "?format=mashup", "?format=single&lang=zh",
              "?format=single&lang=en", "?format=mashup&lang=zh", "?format=mashup&lang=en", "?view=dates"):
        sitemap_urls.append(base + q)
    for d, _ in dates:
        sitemap_urls.append(base + "?date=" + d)
    for t in latest[:500]:
        sitemap_urls.append(base + "?id=" + str(t.get("i", "")))
    sitemap_xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
    sitemap_xml += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for u in sitemap_urls:
        sitemap_xml += "  <url><loc>" + u + "</loc></url>\n"
    sitemap_xml += "</urlset>\n"
    with open(os.path.join(SITE_DIR, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(sitemap_xml)
    print(f"  sitemap.xml: {len(sitemap_urls)} URLs")

    # 9. robots.txt（允许首页/分类等入口，禁止爬取全量数据 JSON 与分片，节省抓取配额）
    robots = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /9gdj-dj-index/data/\n"
        "Disallow: /9gdj-dj-index/?id=\n"
        "Sitemap: " + base + "sitemap.xml\n"
    )
    with open(os.path.join(SITE_DIR, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(robots)
    print("  robots.txt 已生成")

    print(f"\n站点已生成到: {SITE_DIR}")
    print(f"  index.html")
    print(f"  assets/style.css")
    print(f"  assets/app.js")
    print(f"  data/tracks.json ({tracks_size / 1024 / 1024:.1f} MB)")
    print(f"  data/stats.json")
    print(f"  data/dates.json")


if __name__ == "__main__":
    main()
    # 刷新 README 数据概览（与站点数据保持同步）
    try:
        import subprocess, sys
        upd = os.path.join(os.path.dirname(os.path.abspath(__file__)), "update_readme.py")
        if os.path.isfile(upd):
            subprocess.run([sys.executable, upd], check=True)
    except Exception as e:
        print("  README 数据概览更新跳过:", e)

    # 构建自校验：JS 语法 + 版本一致性（防止提交旧版本或坏 JS）
    try:
        import subprocess, sys as _sys
        js_path = os.path.join(SITE_DIR, "assets", "app.js")
        r = subprocess.run(["node", "--check", js_path], capture_output=True, text=True)
        if r.returncode != 0:
            print("  [WARN] app.js 语法检查失败:", r.stderr.strip()[:200])
        else:
            idx_path = os.path.join(SITE_DIR, "index.html")
            idx = open(idx_path, encoding="utf-8").read()
            if ("v=" + BUILD_VER) not in idx:
                print("  [WARN] index.html 版本号不一致（预期 v=" + BUILD_VER + "）")
            else:
                print(f"  自校验通过: app.js 语法 OK / 版本 v{BUILD_VER} 一致")
    except Exception as e:
        print("  自校验跳过:", e)
