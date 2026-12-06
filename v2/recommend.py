import json
import requests
from datetime import datetime
import os
from datetime import datetime, timezone, timedelta

def now_beijing():
    return datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
LATEST_API = "https://macaumarksix.com/api/macaujc2.com"
HISTORY_API = "https://history.macaumarksix.com/history/macaujc2/y/{year}"
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KJ_FILE = os.path.join(BASE_DIR, "kj.json")
REC_FILE = os.path.join(BASE_DIR, "recommend.json")

TRAD_TO_SIMP = {
    "馬": "马", "龍": "龙", "豬": "猪", "雞": "鸡", "牛": "牛", "猴": "猴",
    "兔": "兔", "蛇": "蛇", "虎": "虎", "鼠": "鼠", "狗": "狗", "羊": "羊"
}

ZODIAC_MAP = {
    1:'马',2:'蛇',3:'龙',4:'兔',5:'虎',6:'牛',7:'鼠',8:'猪',9:'狗',10:'鸡',11:'猴',12:'羊',
    13:'马',14:'蛇',15:'龙',16:'兔',17:'虎',18:'牛',19:'鼠',20:'猪',21:'狗',22:'鸡',23:'猴',24:'羊',
    25:'马',26:'蛇',27:'龙',28:'兔',29:'虎',30:'牛',31:'鼠',32:'猪',33:'狗',34:'鸡',35:'猴',36:'羊',
    37:'马',38:'蛇',39:'龙',40:'兔',41:'虎',42:'牛',43:'鼠',44:'猪',45:'狗',46:'鸡',47:'猴',48:'羊',
    49:'马'
}
ALL_ZODIACS = ['马','蛇','龙','兔','虎','牛','鼠','猪','狗','鸡','猴','羊']
ZODIAC_THRESHOLDS = {"overheat": 0.14, "hot": 0.10, "warm": 0.06}
COOLING_THRESHOLD = 2
SCORE_FREQ_WEIGHT = 5
SCORE_MISS_WEIGHT = 1.5


def load_jsonl(path):
    rows = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read().strip()
        if not text:
            return rows
        try:
            obj = json.loads(text)
            if isinstance(obj, dict) and isinstance(obj.get("data"), list):
                return obj["data"]
            if isinstance(obj, list):
                return obj
        except Exception:
            pass
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    except Exception:
        pass
    return rows


def save_json(path, data):
    lines = []
    for row in data:
        lines.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
    content = '{"data": [\n' + ",\n".join(lines) + "\n]}\n"
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def parse_nums(num_str):
    if isinstance(num_str, list):
        return [int(x) for x in num_str if str(x).strip().isdigit()]
    return [int(x) for x in str(num_str).replace("+", "").split(",") if x.strip().isdigit()]


def _extract_list(obj):
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        data = obj.get("data", [])
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return [data]
    return []

def fetch_latest():
    res = requests.get(LATEST_API, timeout=20)
    res.raise_for_status()
    return _extract_list(res.json())

def fetch_year(year):
    url = HISTORY_API.format(year=year)
    res = requests.get(url, timeout=30)
    res.raise_for_status()
    return _extract_list(res.json())


def normalize(items):
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        qishu = str(item.get("expect") or item.get("qishu") or "").strip()
        num_str = str(item.get("openCode") or item.get("num") or "").strip()
        zodiac_str = str(item.get("zodiac") or "").strip()
        date = str(item.get("openTime") or item.get("date") or "").strip()[:10]
        if not qishu or not num_str:
            continue

        nums = parse_nums(num_str)
        if len(nums) < 7:
            continue

        z_list = [z.strip() for z in zodiac_str.split(",") if z.strip()]
        if len(z_list) >= 7:
            zodiacs = [TRAD_TO_SIMP.get(z, z) for z in z_list[:7]]
        else:
            zodiacs = [ZODIAC_MAP.get(n, "") for n in nums[:7]]

        year = qishu[:4] if len(qishu) >= 4 else (date[:4] if date else "")

        out.append({
            "qishu": qishu,
            "year": year,
            "num": ",".join(f"{n:02d}" for n in nums),
            "zodiac": ",".join(zodiacs),
            "date": date,
        })
    return out


def fetch_all_kj():
    try:
        latest_items = normalize(fetch_latest())
        latest_year = int(latest_items[0]["qishu"][:4]) if latest_items else datetime.now().year
    except Exception:
        latest_items = []
        latest_year = datetime.now().year

    all_items = {}
    for y in [latest_year - 1, latest_year]:
        try:
            for it in normalize(fetch_year(y)):
                all_items[it["qishu"]] = it
        except Exception as e:
            print(f"拉取 {y} 年失败: {e}")

    for it in latest_items:
        all_items[it["qishu"]] = it

    return sorted(all_items.values(), key=lambda x: x["qishu"], reverse=True)


def calculate_stats(history, extractor, all_items):
    data = history[:50]
    freq = {}
    last_index = {}
    for i, period in enumerate(data):
        val = extractor(period)
        if val is None:
            continue
        freq[val] = freq.get(val, 0) + 1
        if val not in last_index:
            last_index[val] = i

    result = []
    for item in all_items:
        f = freq.get(item, 0)
        raw_miss = last_index.get(item, 999)
        miss = min(raw_miss, 50)
        consec = 0
        for period in data:
            if extractor(period) == item:
                break
            consec += 1
        if item not in last_index:
            consec = 50
        result.append({
            "id": item,
            "freq": f,
            "freqRate": f / 50,
            "miss": miss,
            "consecutiveMiss": min(consec, 50),
            "periodsSinceLast": raw_miss,
        })
    return result


def categorize(item, thresholds):
    if item["freqRate"] >= thresholds["overheat"]:
        return "hot" if item["miss"] > 10 else "overheat"
    if item["freqRate"] >= thresholds["hot"]:
        return "hot"
    if item["freqRate"] >= thresholds["warm"]:
        return "warm"
    return "cold"


def is_warming_up(item, max_periods=3):
    return item["category"] in ("cold", "warm") and item["periodsSinceLast"] <= max_periods


def unified_select(stats, config, rotate_factor):
    count = config.get("count", 4)
    quotas = config.get("quotas", {})
    score_fn = config.get("scoreFn")
    display = config.get("displayLevels", {})
    shuffle = config.get("shuffle", False)

    default_quotas = {"overheat": 0, "hot": 0, "warm": 3, "cold": 1}
    final = {**default_quotas, **quotas}

    result = []
    used = set()
    cooling = {s["id"] for s in stats if (s["periodsSinceLast"] + 1) <= COOLING_THRESHOLD}

    def seeded_rand(seed):
        import math
        x = math.sin(seed) * 10000
        return x - math.floor(x)

    def select_from_category(category, max_count):
        candidates = [s for s in stats if s["category"] == category and s["id"] not in used]
        candidates = [c for c in candidates if c["id"] not in cooling]
        if not candidates:
            return []
        candidates.sort(key=lambda x: (score_fn(x) if score_fn else x["freq"] * SCORE_FREQ_WEIGHT + (x["miss"] ** 0.5) * SCORE_MISS_WEIGHT), reverse=True)

        pool_size = max(max_count * 3, max_count)
        groups = {}
        for c in candidates:
            groups.setdefault(c["freq"], []).append(c)
        keys = sorted(groups.keys(), reverse=True)
        pool = []
        remaining = pool_size
        for idx, key in enumerate(keys):
            group = groups[key]
            quota = remaining if idx == len(keys) - 1 else round(pool_size * len(group) / len(candidates))
            quota = min(quota, len(group), remaining)
            pool.extend(group[:quota])
            remaining -= quota

        if shuffle:
            for i in range(len(pool) - 1, 0, -1):
                j = int(seeded_rand(rotate_factor + i) * (i + 1))
                pool[i], pool[j] = pool[j], pool[i]

        if len(pool) > max_count:
            max_start = len(pool) - max_count
            start = rotate_factor % (max_start + 1)
            picks = pool[start:start + max_count]
        else:
            picks = pool[:max_count]

        if category == "cold":
            zero_in = [c for c in picks if c["freq"] == 0]
            need = 1 - len(zero_in)
            if need > 0:
                zero_pool = [c for c in candidates if c["freq"] == 0 and c not in picks]
                zero_pool.sort(key=lambda x: x["id"])
                if zero_pool:
                    picks.extend(zero_pool[:need])
                    picks = picks[:max_count]
        return picks

    for cat in ["hot", "warm", "cold"]:
        if final.get(cat, 0) > 0:
            available = len([s for s in stats if s["category"] == cat and s["id"] not in used and s["id"] not in cooling])
            if 0 < available <= final[cat]:
                if available == final[cat]:
                    if rotate_factor % 2 == 0:
                        picks = select_from_category(cat, available)
                        result.extend(picks)
                        used.update(p["id"] for p in picks)
                    else:
                        transfer_to = "warm" if cat == "hot" else ("cold" if cat == "warm" else "warm")
                        final[transfer_to] = final.get(transfer_to, 0) + final[cat]
                        final[cat] = 0
                    continue
                if available < final[cat]:
                    picks = select_from_category(cat, available)
                    result.extend(picks)
                    used.update(p["id"] for p in picks)
                    remaining = final[cat] - len(picks)
                    if remaining > 0:
                        transfer_to = "warm" if cat == "hot" else ("cold" if cat == "warm" else "warm")
                        final[transfer_to] = final.get(transfer_to, 0) + remaining
                    continue

            picks = select_from_category(cat, final[cat])
            result.extend(picks)
            used.update(p["id"] for p in picks)

    if len(result) < count:
        remaining = [s for s in stats if s["id"] not in used and s["id"] not in cooling and s["category"] != "overheat"]
        remaining.sort(key=lambda x: (score_fn(x) if score_fn else x["freq"] * SCORE_FREQ_WEIGHT + (x["miss"] ** 0.5) * SCORE_MISS_WEIGHT), reverse=True)
        for r in remaining:
            if len(result) >= count:
                break
            result.append(r)
            used.add(r["id"])

    core_count = display.get("core", 1)
    supp_count = display.get("supplement", 3) - core_count
    result.sort(key=lambda x: (score_fn(x) if score_fn else x["freq"] * SCORE_FREQ_WEIGHT + (x["miss"] ** 0.5) * SCORE_MISS_WEIGHT), reverse=True)
    for idx, item in enumerate(result):
        if idx < core_count:
            item["level"] = "core"
        elif idx < core_count + supp_count:
            item["level"] = "supplement"
        else:
            item["level"] = "cold"
    return result


def get_hot_zodiacs(history, latest_qishu, count=4):
    stats = calculate_stats(history, lambda p: p["zodiacs"][6], ALL_ZODIACS)
    for item in stats:
        item["zodiac"] = item["id"]
        item["category"] = categorize(item, ZODIAC_THRESHOLDS)
        item["isWarmingUp"] = is_warming_up(item)
        recent_penalty = (2 - item["miss"]) * 5 if item["miss"] <= 2 else 0
        item["score"] = item["freq"] * SCORE_FREQ_WEIGHT + (item["miss"] ** 0.5) * SCORE_MISS_WEIGHT - recent_penalty

    def score_fn(item):
        recent_penalty = (2 - item["miss"]) * 5 if item["miss"] <= 2 else 0
        return item["freq"] * SCORE_FREQ_WEIGHT + (item["miss"] ** 0.5) * SCORE_MISS_WEIGHT - recent_penalty

    return unified_select(stats, {
        "count": count,
        "quotas": {"overheat": 0, "hot": 0, "warm": 3, "cold": 1},
        "scoreFn": score_fn,
        "shuffle": False,
        "displayLevels": {"core": 1, "supplement": 3},
    }, latest_qishu)

def get_hot_zodiacs_3(history, latest_qishu, quotas):
    stats = calculate_stats(history, lambda p: p["zodiacs"][6], ALL_ZODIACS)

    for item in stats:
        item["zodiac"] = item["id"]
        item["category"] = categorize(item, ZODIAC_THRESHOLDS)
        item["isWarmingUp"] = is_warming_up(item)
        recent_penalty = (2 - item["miss"]) * 5 if item["miss"] <= 2 else 0
        item["score"] = item["freq"] * SCORE_FREQ_WEIGHT + (item["miss"] ** 0.5) * SCORE_MISS_WEIGHT - recent_penalty

    def score_fn(item):
        recent_penalty = (2 - item["miss"]) * 5 if item["miss"] <= 2 else 0
        return item["freq"] * SCORE_FREQ_WEIGHT + (item["miss"] ** 0.5) * SCORE_MISS_WEIGHT - recent_penalty

    return unified_select(stats, {
        "count": 3,
        "quotas": quotas,          # 3warm 或 2warm1cold
        "scoreFn": score_fn,
        "shuffle": False,
        "displayLevels": {"core": 1, "supplement": 3},
    }, latest_qishu)

def main():
    old_kj = load_jsonl(KJ_FILE)
    old_rec = load_jsonl(REC_FILE)

    # 1. 先调 LATEST_API 拿最新期号
    latest_expect = None
    try:
        latest_items = normalize(fetch_latest())
        if latest_items:
            latest_expect = latest_items[0]["qishu"]
    except Exception as e:
        print("LATEST_API 调用失败:", e)

    # 2. 判断 kj.json 是否已是最新
    kj_latest = old_kj[0]["qishu"] if old_kj else None

    if latest_expect and kj_latest == latest_expect:
        print(f"kj.json 已是最新（{latest_expect}），跳过 HISTORY_API")
        kj = old_kj
    else:
        print(f"kj.json 最新={kj_latest}，接口最新={latest_expect}，开始拉取历史...")
        kj = fetch_all_kj()
        if not kj:
            print("拉取失败，使用旧 kj.json")
            kj = old_kj
        if not kj:
            print("无开奖数据，退出")
            return
        kj = sorted(kj, key=lambda x: x["qishu"], reverse=True)[:150]
        save_json(KJ_FILE, kj)
        print(f"kj.json 已更新，共 {len(kj)} 期")

    # 3. 后续逻辑统一用 kj
    latest_qishu = int(kj[0]["qishu"])
    current_period = latest_qishu + 1

    if any(int(r.get("expect", 0)) == current_period for r in old_rec):
        print(f"{current_period} 期推荐已存在，跳过")
        return

    history = [
        {"qishu": item["qishu"], "nums": [int(x) for x in item["num"].split(",")],
         "zodiacs": item["zodiac"].split(",")}
        for item in kj
    ]
    hot_zodiacs = get_hot_zodiacs(history, latest_qishu, 4)
    hot_zodiacs_3 = get_hot_zodiacs_3(history, latest_qishu, {"overheat": 0, "hot": 0, "warm": 2, "cold": 1})

    record = {
        "expect": current_period,
        "zodiacNums": [z["zodiac"] for z in hot_zodiacs],
        "zodiacTop3": [z["zodiac"] for z in hot_zodiacs_3],
        "date": now_beijing(),
    }

    old_rec.insert(0, record)
    old_rec = sorted(old_rec, key=lambda x: int(x.get("expect", 0)), reverse=True)
    save_json(REC_FILE, old_rec)
    print(f"已生成 {current_period} 期生肖推荐：{[z['zodiac'] for z in hot_zodiacs]}")

if __name__ == "__main__":
    main()