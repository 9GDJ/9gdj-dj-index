#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
公开列表页爬虫（仅元数据，不下载任何音频文件；源站地址由环境变量/本地 .env 提供）。

用法:
    python scrape.py                  # 全量抓取，自动断点续抓
    python scrape.py --pages 1-3      # 只抓第 1-3 页（测试用）
    python scrape.py --max-workers 3  # 调整并发数

输出:
    data/raw_tracks.csv   — 全量曲目元数据（UTF-8, 含 BOM 以便 Excel 打开）
    data/raw_tracks.json  — 同上的 JSON 数组
    data/scrape_state.json — 断点状态（已完成页码、失败页码）
"""

import argparse
import csv
import json
import os
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta

BEIJING_TZ = timezone(timedelta(hours=8))   # 入库时间统一按北京时间（Actions runner 默认 UTC）

import requests
from bs4 import BeautifulSoup

# ── 配置 ──────────────────────────────────────────────
def _load_base_url():
    """源站地址：优先环境变量（GitHub Actions Secret），其次项目根 .env（本地，已被 .gitignore 排除）"""
    url = os.environ.get("SOURCE_BASE_URL", "")
    if not url:
        env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
        if os.path.isfile(env_path):
            with open(env_path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("SOURCE_BASE_URL="):
                        url = line.split("=", 1)[1].strip().strip('"').strip("'")
                        break
    if not url:
        print("[错误] 未配置 SOURCE_BASE_URL（请在 GitHub Secret 或项目根 .env 中设置）", file=sys.stderr)
        sys.exit(2)
    return url.rstrip("/")

BASE_URL = _load_base_url()
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
MAX_RETRIES = 4
TIMEOUT = 20
DELAY_MIN = 0.3
DELAY_MAX = 0.9

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(PROJECT_DIR, "data")
CSV_PATH = os.path.join(DATA_DIR, "raw_tracks.csv")
JSON_PATH = os.path.join(DATA_DIR, "raw_tracks.json")
STATE_PATH = os.path.join(DATA_DIR, "scrape_state.json")

CSV_FIELDS = ["id", "source_url", "filename", "size_mib", "time"]

# 源站独立的串烧分类列表（首页分页几乎不含串烧，必须单独抓）
# 顺序按导航出现顺序；同一首可能出现在多个分类，最终按 id 去重
CATEGORY_IDS = [1, 13, 14, 96, 12, 2, 97, 15, 3, 16, 17, 98]
CATEGORY_MAX_PAGES = 400          # 单分类翻页上限（防御性，正常 30~80 页）
CATEGORY_NEW_PAGES = 2            # 每轮增量：各分类只翻最近 2 页


# ── 工具函数 ──────────────────────────────────────────
def ensure_dirs():
    os.makedirs(DATA_DIR, exist_ok=True)


def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"completed_pages": [], "failed_pages": [], "total_pages": None}


def save_state(state):
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def parse_size(text):
    """'14.47 MiB' -> 14.47; 无法解析返回 None。"""
    if not text:
        return None
    m = re.search(r"([\d.]+)", text.strip())
    return float(m.group(1)) if m else None


def parse_page(html):
    """解析一页 HTML，返回 (tracks_list, max_page_or_None)。"""
    soup = BeautifulSoup(html, "lxml")
    tracks = []

    # 数据表体中的行：排除 class="collapse" 的音频展开行
    tbody = soup.find("tbody")
    if tbody is None:
        return tracks, None

    for tr in tbody.find_all("tr", recursive=False):
        if tr.get("class") and "collapse" in tr.get("class", []):
            continue
        tds = tr.find_all("td", recursive=False)
        if len(tds) < 6:
            continue

        # td[0] ID
        id_text = tds[0].get_text(strip=True)
        try:
            track_id = int(id_text)
        except (ValueError, TypeError):
            continue

        # td[1] 来源 URL
        source_url = tds[1].get_text(strip=True)

        # td[2] 文件名（在 <a> 内的 span 中）
        filename = ""
        a_tag = tds[2].find("a")
        if a_tag:
            filename = a_tag.get_text(strip=True)
        else:
            filename = tds[2].get_text(strip=True)

        # td[4] 大小（td[3] 是按钮列）
        size_text = tds[4].get_text(strip=True) if len(tds) > 4 else ""
        size_mib = parse_size(size_text)

        # td[5] 时间（源站发布时间，不采用；入库时间统一为本站北京时间，保证与「入库时间」展示一致）
        time_text = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M")

        tracks.append({
            "id": track_id,
            "source_url": source_url,
            "filename": filename,
            "size_mib": size_mib,
            "time": time_text,
        })

    # 解析分页：找最大页码
    max_page = None
    pagination = soup.find("ul", class_="pagination")
    if pagination:
        page_nums = []
        for a in pagination.find_all("a"):
            href = a.get("href", "")
            m = re.search(r"[?&]page=(\d+)", href)
            if m:
                page_nums.append(int(m.group(1)))
        # 也检查 span（当前页/禁用页）
        for span in pagination.find_all("span"):
            txt = span.get_text(strip=True)
            if txt.isdigit():
                page_nums.append(int(txt))
        if page_nums:
            max_page = max(page_nums)

    return tracks, max_page


def fetch_page(session, page_num):
    """抓取单页，带重试。返回 (tracks, max_page) 或抛出异常。"""
    url = f"{BASE_URL}?page={page_num}" if page_num > 1 else BASE_URL
    last_exc = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))
            resp = session.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=False)

            # 302 可能是限流
            if resp.status_code == 302:
                wait = 2 ** attempt + random.uniform(0, 1)
                print(f"  [page {page_num}] 302 redirect, retry {attempt}/{MAX_RETRIES}, wait {wait:.1f}s")
                time.sleep(wait)
                continue
            if resp.status_code == 429:
                wait = 3 ** attempt + random.uniform(0, 2)
                print(f"  [page {page_num}] 429 rate-limited, retry {attempt}/{MAX_RETRIES}, wait {wait:.1f}s")
                time.sleep(wait)
                continue
            if resp.status_code >= 500:
                wait = 2 ** attempt
                print(f"  [page {page_num}] {resp.status_code}, retry {attempt}/{MAX_RETRIES}, wait {wait:.1f}s")
                time.sleep(wait)
                continue

            resp.raise_for_status()
            tracks, max_page = parse_page(resp.text)
            return tracks, max_page

        except requests.RequestException as e:
            last_exc = e
            wait = 2 ** attempt + random.uniform(0, 1)
            print(f"  [page {page_num}] request error: {e}, retry {attempt}/{MAX_RETRIES}, wait {wait:.1f}s")
            time.sleep(wait)

    raise RuntimeError(f"page {page_num} failed after {MAX_RETRIES} retries: {last_exc}")


def category_url(cid, page):
    return f"{BASE_URL}/djlist/{cid}_{page}.html"


def parse_category_page(html):
    """解析串烧分类列表页：表格 class=list_musiclist，行内含 checkbox 编号、标题、SIZE xx MB。"""
    soup = BeautifulSoup(html, "lxml")
    table = soup.find("table", class_="list_musiclist")
    tracks = []
    if table is None:
        return tracks
    now_text = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M")
    for tr in table.find_all("tr"):
        inp = tr.find("input", class_="sortid")
        if inp is None:
            continue
        try:
            track_id = int(inp.get("value"))
        except (ValueError, TypeError):
            continue
        a_tag = tr.find("a", href=re.compile(r"/play/\d+\.html"))
        filename = ""
        if a_tag is not None:
            filename = (a_tag.get("title") or a_tag.get_text(strip=True) or "").strip()
        # 分类页标题只给曲名，不带扩展名；补 .mp3 以与首页列表口径一致（清洗规则按扩展名判断有效性）
        if filename and not re.search(r"\.(mp3|wav|flac|aac|m4a)$", filename, re.I):
            filename = filename + ".mp3"
        size_mib = None
        for span in tr.find_all("span"):
            m = re.search(r"SIZE\s*([\d.]+)\s*MB", span.get_text(" ", strip=True), re.I)
            if m:
                size_mib = float(m.group(1))
                break
        # 源站每一行都有上传日期（如 2026/12/19）；优先用它，否则整批串烧都会显示同一个抓取时刻
        pub_date = None
        mdate = re.search(r"(20\d{2})[/-](\d{1,2})[/-](\d{1,2})", tr.get_text(" ", strip=True))
        if mdate:
            pub_date = "%s-%02d-%02d" % (mdate.group(1), int(mdate.group(2)), int(mdate.group(3)))
        tracks.append({
            "id": track_id,
            "source_url": f"{BASE_URL}/play/{track_id}.html",
            "filename": filename,
            "size_mib": size_mib,
            "time": pub_date or now_text,
        })
    return tracks


def fetch_category_page(session, cid, page_num, retries=None, timeout=None):
    """抓取某分类某页，带重试。轻量检测可传 retries=1 + 更短 timeout，避免拖慢定时任务。"""
    url = category_url(cid, page_num)
    retries = MAX_RETRIES if retries is None else retries
    timeout = TIMEOUT if timeout is None else timeout
    last_exc = None
    for attempt in range(1, retries + 1):
        try:
            time.sleep(random.uniform(0.1, 0.3) if retries == 1 else random.uniform(DELAY_MIN, DELAY_MAX))
            resp = session.get(url, headers=HEADERS, timeout=timeout, allow_redirects=False)
            if resp.status_code in (302, 429) or resp.status_code >= 500:
                if attempt >= retries:
                    raise RuntimeError(f"category {cid} page {page_num} status {resp.status_code}")
                wait = 2 ** attempt + random.uniform(0, 1)
                print(f"  [cat {cid} p{page_num}] {resp.status_code}, retry {attempt}/{retries}, wait {wait:.1f}s")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return parse_category_page(resp.text)
        except requests.RequestException as e:
            last_exc = e
            if attempt >= retries:
                break
            time.sleep(2 ** attempt + random.uniform(0, 1))
    raise RuntimeError(f"category {cid} page {page_num} failed: {last_exc}")


def crawl_categories(session, known_ids, full=False, workers=3):
    """抓全部串烧分类。

    full=False：仅各分类最近 CATEGORY_NEW_PAGES 页（增量，且遇到整页已知即提前停止）；
    full=True：从第 1 页翻到空页，补齐历史串烧（一次性回填）。
    """
    results = []
    stats = []
    mode = "全量回填" if full else "增量"
    print(f"\n开始抓取串烧分类（{len(CATEGORY_IDS)} 个分类，{mode}）...")

    def work(cid):
        pages = CATEGORY_MAX_PAGES if full else CATEGORY_NEW_PAGES
        got, seen_pages, known_streak = [], 0, 0
        for page in range(1, pages + 1):
            try:
                tracks = fetch_category_page(session, cid, page)
            except Exception as e:
                print(f"  [cat {cid}] p{page} 失败: {e}")
                break
            if not tracks:
                break
            seen_pages += 1
            got.extend(tracks)
            fresh = sum(1 for t in tracks if str(t["id"]) not in known_ids)
            if not full:
                if fresh == 0:
                    known_streak += 1
                    if known_streak >= 1 and page >= 2:
                        break
                else:
                    known_streak = 0
            if page % 20 == 0:
                print(f"  [cat {cid}] 已翻 {page} 页，累计 {len(got)} 条")
        return cid, got, seen_pages

    cids = list(CATEGORY_IDS)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(work, cid): cid for cid in cids}
        for fut in as_completed(futures):
            try:
                cid, got, pages = fut.result()
                results.extend(got)
                stats.append((cid, len(got), pages))
            except Exception as e:
                print(f"  分类 {futures[fut]} 整体失败: {e}")

    total = len(results)
    uniq = len({t["id"] for t in results})
    print(f"  串烧分类抓取完成: {total} 条（去重 {uniq} 条）")
    for cid, n, p in sorted(stats):
        print(f"    分类 {cid}: {n} 条 / {p} 页")
    return results


def detect_total_pages(session):
    """抓第一页，从分页器推断总页数。"""
    print("检测总页数...")
    tracks, max_page = fetch_page(session, 1)
    if max_page is None:
        # 兜底：逐页探测直到空页
        print("  分页器未找到页码，使用逐页探测...")
        probe = 100
        while True:
            t, _ = fetch_page(session, probe)
            if len(t) == 0:
                # 二分查找
                lo, hi = probe // 2, probe
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    t, _ = fetch_page(session, mid)
                    if len(t) > 0:
                        lo = mid
                    else:
                        hi = mid - 1
                max_page = lo
                break
            probe *= 2
    print(f"  总页数: {max_page}")
    return max_page, tracks


def append_csv(tracks):
    """增量写入 CSV（如果文件不存在则写表头）。"""
    file_exists = os.path.exists(CSV_PATH) and os.path.getsize(CSV_PATH) > 0
    with open(CSV_PATH, "a", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        if not file_exists:
            writer.writeheader()
        for t in tracks:
            writer.writerow(t)


def deduplicate_csv():
    """按 id 去重 CSV，保持首次出现顺序。
    同一 id 出现多次时，优先保留「时间更完整/更真实」的一条：
    源站上传日期（YYYY-MM-DD，10 位）优先于抓取时刻（YYYY-MM-DD HH:MM，16 位），
    避免历史回填的行把真实上传日期覆盖成同一天的抓取时间。
    """
    if not os.path.exists(CSV_PATH):
        return 0
    order = []
    best = {}
    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rid = row.get("id", "")
            if not rid:
                continue
            if rid not in best:
                order.append(rid)
                best[rid] = row
                continue
            cur = best[rid]
            cur_t = str(cur.get("time") or "")
            new_t = str(row.get("time") or "")
            # 10 位=源站上传日期，16 位=抓取时刻；同长度保留先出现的
            if len(new_t) == 10 and len(cur_t) != 10:
                best[rid] = row
    rows = [best[rid] for rid in order]
    with open(CSV_PATH, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def csv_to_json():
    """将最终 CSV 转为 JSON。"""
    rows = []
    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # size_mib 转回 float
            try:
                row["size_mib"] = float(row["size_mib"]) if row["size_mib"] else None
            except (ValueError, TypeError):
                row["size_mib"] = None
            try:
                row["id"] = int(row["id"])
            except (ValueError, TypeError):
                pass
            rows.append(row)
    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    return len(rows)


def rebuild_csv_from_site_json():
    """CSV 缺失（如 .gitignore 后 Actions 全新 runner）时，从 site/data/tracks.json 重建历史数据。

    站点 JSON 字段映射：i→id, n→filename, s→size_mib, t→time, u→source_url。
    保证每日增量抓取前 CSV 始终包含全量历史，避免数据被截断为首页 50 条。
    """
    site_json = os.path.join(PROJECT_DIR, "site", "data", "tracks.json")
    if os.path.exists(CSV_PATH) and os.path.getsize(CSV_PATH) > 0:
        return 0
    if not os.path.exists(site_json):
        print("  [warn] CSV 缺失且无 site/data/tracks.json 可重建，将从首页重新积累")
        return 0
    with open(site_json, "r", encoding="utf-8") as f:
        arr = json.load(f)
    with open(CSV_PATH, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        for t in arr:
            w.writerow({
                "id": t.get("i", ""),
                "source_url": t.get("u", ""),
                "filename": t.get("n", ""),
                "size_mib": t.get("s", ""),
                "time": t.get("t", ""),
            })
    print(f"  CSV 已从 site/data/tracks.json 重建: {len(arr)} 条")
    return len(arr)


def check_new(session):
    """轻量检测：抓首页 + 各串烧分类首页，对比站点已有 id，返回新增数量（不写任何文件）。

    返回 -1 表示首页与分类都请求失败（由调用方决定退出码）。
    """
    existing = set()
    site_json = os.path.join(PROJECT_DIR, "site", "data", "tracks.json")
    if os.path.exists(site_json):
        with open(site_json, "r", encoding="utf-8") as f:
            for t in json.load(f):
                existing.add(str(t.get("i")))

    new_ids = []
    home_ok = False
    try:
        tracks, _ = detect_total_pages(session)
        home_ok = True
        new_ids += [t["id"] for t in tracks if str(t["id"]) not in existing]
    except Exception as e:
        print(f"  check-new 首页抓取失败: {e}")

    cat_ok = 0
    for cid in CATEGORY_IDS:
        try:
            # 轻量检测：单次尝试、8s 超时，宁可漏一次也不拖慢 30 分钟一跑的任务
            tracks = fetch_category_page(session, cid, 1, retries=1, timeout=8)
            cat_ok += 1
            new_ids += [t["id"] for t in tracks if str(t["id"]) not in existing]
        except Exception as e:
            print(f"  check-new 分类 {cid} 失败: {e}")

    if not home_ok and cat_ok == 0:
        return -1
    uniq = len(set(new_ids))
    print(f"  首页{'正常' if home_ok else '失败'}，分类成功 {cat_ok}/{len(CATEGORY_IDS)}，新增 {uniq} 条")
    return uniq


def main():
    parser = argparse.ArgumentParser(description="公开列表页爬虫")
    parser.add_argument("--pages", type=str, default=None,
                        help="只抓指定页码范围，如 1-3 或 5（测试用）")
    parser.add_argument("--max-workers", type=int, default=5)
    parser.add_argument("--reset", action="store_true",
                        help="清空已有数据和状态，重新开始")
    parser.add_argument("--check-new", action="store_true",
                        help="轻量检测模式：抓首页与各串烧分类首页对比已有 id，打印新增数量（不写文件）")
    parser.add_argument("--categories", choices=["new", "full", "none"], default="new",
                        help="串烧分类抓取模式：new=各分类最近 2 页（默认）；full=全量回填；none=不抓")
    parser.add_argument("--repair-pages", type=int, default=0,
                        help="补抓历史缺页：本轮额外抓 N 个『从未抓过』的首页页码（0=不补）")
    args = parser.parse_args()

    ensure_dirs()
    session = requests.Session()

    # 轻量检测模式：供每小时定时任务使用（有新数据才触发完整流程）
    # 只输出一个数字（新增数），抑制内部 print，避免污染 GITHUB_OUTPUT
    if args.check_new:
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            n = check_new(session)
        # 只输出一个合法整数：-1 = 源站不可达；失败也以 0 退出，避免调用方
        # 拿到多行/非数字输出把它写进 GITHUB_OUTPUT 导致 "Invalid format"
        print(n if n >= 0 else -1)
        return

    rebuild_csv_from_site_json()

    if args.reset:
        for p in [CSV_PATH, JSON_PATH, STATE_PATH]:
            if os.path.exists(p):
                os.remove(p)
        print("已重置状态和数据文件。")

    state = load_state()

    # 确定要抓的页码（首页列表可能整体不可用，此时仍继续抓串烧分类）
    home_ok = True
    if args.pages:
        if "-" in args.pages:
            lo, hi = map(int, args.pages.split("-"))
            pages_to_fetch = list(range(lo, hi + 1))
        else:
            pages_to_fetch = [int(args.pages)]
        total_pages = max(pages_to_fetch)
    else:
        try:
            total_pages, first_page_tracks = detect_total_pages(session)
        except Exception as e:
            print(f"[warn] 首页列表不可用，跳过首页分页：{e}")
            home_ok = False
            total_pages, first_page_tracks = 0, []
        # 只增不减：源站分页器偶尔只暴露少量页码（如 50），不能因此把历史总页数改小，
        # 否则缺页统计会失真、补抓目标丢失
        _prev_total = int(state.get("total_pages") or 0)
        total_pages = max(total_pages, _prev_total)
        state["total_pages"] = total_pages
        save_state(state)
        # 第一页已经抓了，直接写入
        if first_page_tracks:
            append_csv(first_page_tracks)
            state["completed_pages"].append(1)
            save_state(state)
            print(f"  第 1 页: {len(first_page_tracks)} 条")
        # 增量窗口：重抓最新 5 页（约 250 条）
        # 依据：最近 30 天源站单日入库峰值 245 条（2026-09-21），3 页(150 条)会漏掉第 4 页起的曲目
        # 且漏抓的曲目不会再回到首页，属于永久性丢失；5 页可覆盖历史单日峰值
        pages_to_fetch = [p for p in range(2, 6) if p <= total_pages]

    print(f"\n开始抓取 {len(pages_to_fetch)} 页 (并发 {args.max_workers})...")
    start_time = time.time()
    success_count = 0
    fail_count = 0

    with ThreadPoolExecutor(max_workers=args.max_workers) as executor:
        future_to_page = {
            executor.submit(fetch_page, session, p): p
            for p in pages_to_fetch
        }
        for future in as_completed(future_to_page):
            page = future_to_page[future]
            try:
                tracks, _ = future.result()
                if tracks:
                    append_csv(tracks)
                state["completed_pages"].append(page)
                success_count += 1
                if success_count % 20 == 0 or success_count == len(pages_to_fetch):
                    elapsed = time.time() - start_time
                    rate = success_count / elapsed if elapsed > 0 else 0
                    eta = (len(pages_to_fetch) - success_count) / rate if rate > 0 else 0
                    print(f"  进度: {success_count}/{len(pages_to_fetch)} 页 "
                          f"({rate:.1f}页/s, ETA {eta/60:.1f}min)")
                if success_count % 100 == 0:
                    save_state(state)
            except Exception as e:
                print(f"  [page {page}] 最终失败: {e}")
                state["failed_pages"].append(page)
                fail_count += 1

    save_state(state)
    elapsed = time.time() - start_time
    print(f"\n抓取完成: 成功 {success_count} 页, 失败 {fail_count} 页, 耗时 {elapsed/60:.1f} 分钟")

    # 重试失败页（串行，更保守）
    if state["failed_pages"]:
        print(f"\n重试 {len(state['failed_pages'])} 个失败页（串行）...")
        still_failed = []
        for page in state["failed_pages"]:
            try:
                tracks, _ = fetch_page(session, page)
                if tracks:
                    append_csv(tracks)
                state["completed_pages"].append(page)
                print(f"  page {page}: 重试成功 ({len(tracks)} 条)")
            except Exception as e:
                still_failed.append(page)
                print(f"  page {page}: 仍失败: {e}")
        state["failed_pages"] = still_failed
        save_state(state)

    # 历史缺页补抓：早期运行曾因分批中断留下从未抓过的页码（这些页里的曲目已滚出首页，属永久丢失）
    # 每轮补抓一个小批量，跑几天即可补齐，避免单次长时间占用 runner
    if args.repair_pages and not args.pages and state.get("total_pages"):
        total_p = int(state["total_pages"])
        done = set(state["completed_pages"])
        failed = set(state["failed_pages"])
        missing = [p for p in range(1, total_p + 1) if p not in done and p not in failed]
        print(f"\n历史缺页: 共 {len(missing)} 页未抓，本轮补抓 {min(args.repair_pages, len(missing))} 页")
        batch = missing[: args.repair_pages]
        if batch:
            fixed = 0
            bad = 0
            with ThreadPoolExecutor(max_workers=args.max_workers) as executor:
                futs = {executor.submit(fetch_page, session, p): p for p in batch}
                for fut in as_completed(futs):
                    page = futs[fut]
                    try:
                        tracks, _ = fut.result()
                        if tracks:
                            append_csv(tracks)
                        state["completed_pages"].append(page)
                        fixed += 1
                        if fixed % 20 == 0:
                            save_state(state)
                    except Exception as e:
                        state["failed_pages"].append(page)
                        bad += 1
                        print(f"  [repair page {page}] 失败: {e}")
            save_state(state)
            print(f"  补抓完成: 成功 {fixed} 页, 失败 {bad} 页")

    # 串烧分类：首页列表几乎不含串烧，必须单独抓
    if args.categories != "none":
        known = set()
        site_json = os.path.join(PROJECT_DIR, "site", "data", "tracks.json")
        if os.path.exists(site_json):
            try:
                with open(site_json, "r", encoding="utf-8") as f:
                    for t in json.load(f):
                        known.add(str(t.get("i")))
            except Exception as e:
                print(f"[warn] 读取站点已有 id 失败: {e}")
        if os.path.exists(CSV_PATH) and os.path.getsize(CSV_PATH) > 0:
            with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    if row.get("id"):
                        known.add(str(row["id"]))
        cat_tracks = crawl_categories(session, known, full=(args.categories == "full"))
        if cat_tracks:
            append_csv(cat_tracks)
            print(f"  串烧分类已写入 CSV: {len(cat_tracks)} 条")

    # 去重 & 转 JSON
    print("\n去重并生成 JSON...")
    unique_count = deduplicate_csv()
    json_count = csv_to_json()
    print(f"  CSV 去重后: {unique_count} 条")
    print(f"  JSON 记录: {json_count} 条")

    # 覆盖率报告
    completed = len(set(state["completed_pages"]))
    total = state.get("total_pages") or total_pages or 0
    pct = (completed / total * 100) if total else 0
    print(f"\n=== 抓取报告 ===")
    print(f"  首页总数: {total}{'' if home_ok else '（本轮首页不可用）'}")
    print(f"  已完成页: {completed} ({pct:.1f}%)")
    print(f"  失败页: {state['failed_pages']}")
    print(f"  去重后曲目数: {unique_count}")
    print(f"  CSV: {CSV_PATH}")
    print(f"  JSON: {JSON_PATH}")


if __name__ == "__main__":
    main()
