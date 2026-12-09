#!/usr/bin/env python3
"""hei5 SEO build: bf.html + deals.json -> prerendered index.html, category pages, JSON-LD, sitemap.xml, robots.txt.
usage: python3 build_seo.py <bf.html> <deals.json> <outdir>
bf.html stays the source; this only writes generated copies. Any error -> exit 1 (sync.sh falls back to raw bf.html)."""
import json, sys, os, re, html, datetime

SITE = "https://hei5.life404.cc"
CATS = [  # (cat, slug, title, h1 sub, description)
    ("VPS", "vps", "VPS优惠 2026：便宜美国VPS、CN2 GIA线路推荐", "VPS 优惠",
     "便宜VPS优惠汇总：RackNerd、DMIT、CloudCone、六六云等年付特价与优惠码，标注线路、配置与核实日期，过期自动下架。"),
    ("AI 订阅", "ai", "AI订阅优惠：Claude、ChatGPT、Gemini 官方折扣汇总", "AI 订阅优惠",
     "Claude、ChatGPT、Gemini 等AI订阅的官方优惠与免费试用，每条标注核实日期。"),
    ("AI Agent", "agent", "个人AI Agent推荐与邀请码", "AI Agent 推荐",
     "个人AI Agent推荐：Hark、Cue 等，附邀请码与使用场景，每条标注核实日期。"),
    ("数码", "digital", "数码好价：京东、天猫、拼多多百亿补贴汇总", "数码好价",
     "国内平台数码好价：京东自营与国补、天猫与拼多多百亿补贴、苹果与微软中国官方，每条标注核实日期。"),
    ("eSIM", "esim", "eSIM推荐：中国大陆可用、大流量海外出口eSIM与邀请码", "eSIM 推荐",
     "中国大陆可用的eSIM：Saily、Roamless、BNESIM、RedteaGO 邀请码，以及大流量中港澳与海外出口方案。"),
    ("域名建站", "domain", "域名注册与建站优惠：便宜域名、首年特价汇总", "域名建站优惠",
     "域名注册、续费与建站服务的官方优惠汇总，每条标注核实日期。"),
]
E = lambda s: html.escape(str(s or ""), quote=True)


def expired(x, today):
    return bool(x.get("expires")) and x["expires"] < today


def price_of(s):
    s = str(s or "")
    cur = "USD" if "$" in s else "CNY" if ("¥" in s or "￥" in s or "元" in s) else "EUR" if "€" in s else "HKD" if "HK" in s else ""
    m = re.search(r"(\d+(?:\.\d+)?)", s.replace(",", ""))
    return (m.group(1), cur) if (m and cur) else (None, None)


def card(x):
    codes = ""
    cs = [(x.get("code"), "优惠码" if x.get("ref") else ""), (x.get("ref"), "邀请码")]
    cs = [c for c in cs if c[0]]
    if cs:
        codes = '<div class="codes">' + "".join(
            f'<div class="code">{f"<span class=cl>{c[1]}</span>" if c[1] else ""}<code>{E(c[0])}</code></div>' for c in cs) + "</div>"
    meta = "".join(f"<span>{p}{E(x.get(k))}</span>" for k, p in (("region", "📍 "), ("ends", "⏳ "), ("verified", "✓ 核实 ")) if x.get(k))
    return (f'<div class="c"><div class="top"><div class="n">{E(x["name"])}</div><span class="cat">{E(x["cat"])}</span></div>'
            + (f'<div class="spec">{E(x.get("spec"))}</div>' if x.get("spec") else "")
            + f'<div class="p"><b>{E(x.get("price"))}</b>' + (f'<s>{E(x.get("orig"))}</s>' if x.get("orig") else "") + "</div>"
            + (f'<div class="note">{E(x.get("note"))}</div>' if x.get("note") else "")
            + codes + f'<div class="meta">{meta}</div>'
            + f'<a class="go" href="{E(x["url"])}" target="_blank" rel="noopener nofollow sponsored">去看看 →</a></div>')


def jsonld(items, url, name, desc, updated):
    lst = []
    for i, x in enumerate(items, 1):
        o = {"@type": "Offer", "name": x["name"], "url": x["url"], "category": x["cat"],
             "description": " · ".join(v for v in (x.get("spec"), x.get("region"), x.get("note")) if v)}
        p, c = price_of(x.get("price"))
        if p:
            o["price"], o["priceCurrency"] = p, c
        if x.get("expires"):
            o["validThrough"] = x["expires"]
        if x.get("code") or x.get("ref"):
            o["description"] += f" · 优惠码/邀请码 {x.get('code') or x.get('ref')}"
        lst.append({"@type": "ListItem", "position": i, "item": o})
    g = [
        {"@type": "WebSite", "@id": SITE + "/#site", "url": SITE + "/", "name": "优惠雷达 · 生活404", "inLanguage": "zh-CN",
         "publisher": {"@type": "Organization", "name": "生活404", "url": "https://life404.cc/"}},
        {"@type": "CollectionPage", "url": url, "name": name, "description": desc, "inLanguage": "zh-CN",
         "isPartOf": {"@id": SITE + "/#site"}, "dateModified": updated,
         "mainEntity": {"@type": "ItemList", "numberOfItems": len(lst), "itemListElement": lst}},
    ]
    return '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@graph": g}, ensure_ascii=False).replace("</", "<\\/") + "</script>"


def set_meta(h, title, desc, url):
    h = re.sub(r"<title>.*?</title>", f"<title>{E(title)}</title>", h, 1, re.S)
    for pat, val in ((r'(<meta name="description" content=")[^"]*', desc), (r'(<meta property="og:description" content=")[^"]*', desc),
                     (r'(<meta property="og:title" content=")[^"]*', title), (r'(<meta property="og:url" content=")[^"]*', url),
                     (r'(<link rel="canonical" href=")[^"]*', url)):
        h = re.sub(pat, lambda m: m.group(1) + E(val), h, 1)
    return h


def page(src, items, live_all, cat, url, title, desc, h1sub, updated):
    h = set_meta(src, title, desc, url)
    shown = [x for x in live_all if cat is None or x["cat"] == cat]
    # prerender cards (JS draw() replaces them once deals.json loads)
    h = h.replace('<div class="grid" id="grid"></div>', '<div class="grid" id="grid">' + "".join(card(x) for x in shown) + "</div>", 1)
    h = h.replace('<div class="big" id="big">--<small id="bigs">条有效优惠</small></div>',
                  f'<div class="big" id="big">{len(shown)}<small id="bigs">条有效优惠 · 最近更新 {E(updated[5:10].replace("-", "."))}</small></div>', 1)
    if cat:
        h = h.replace('<h1>优惠<b>雷达</b></h1>', f'<h1>优惠<b>雷达</b></h1><h2 class="sub" style="margin:4px 0 0;font-size:15px">{E(h1sub)}</h2>', 1)
        # default tab = this category (generated copy only)
        h = h.replace('let all=[],cat="全部"', f'const DEF={json.dumps(cat, ensure_ascii=False)};let all=[],cat=DEF', 1)
        h = h.replace('if(cat!="全部")u.set("cat",cat)', 'if(cat!=DEF)u.set("cat",cat)', 1)
    # crawlable category links
    nav = '<nav class="seocat" aria-label="分类" style="max-width:1200px;margin:8px auto 0;padding:0 16px;text-align:center;font-size:13px;color:var(--mut);line-height:2">' + " · ".join(
        [f'<a href="/" style="color:inherit">全部优惠</a>'] + [f'<a href="/{s}/" style="color:inherit">{E(t)}</a>' for c, s, _, t, _ in CATS if any(x["cat"] == c for x in live_all)]) + "</nav>"
    h = h.replace("</main>", "</main>" + nav, 1)
    h = h.replace("</head>", jsonld(shown, url, title, desc, updated) + "\n</head>", 1)
    return h


def main():
    srcf, dealsf, out = sys.argv[1:4]
    src = open(srcf, encoding="utf-8").read()
    d = json.load(open(dealsf, encoding="utf-8"))
    assert d["items"] and 'id="grid"' in src and "</main>" in src
    today = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=8)).strftime("%Y-%m-%d")  # US Pacific-ish, same as front end
    order = [c[0] for c in CATS]
    live = [x for x in d["items"] if not expired(x, today)]
    live.sort(key=lambda x: order.index(x["cat"]) if x["cat"] in order else 99)
    updated = d.get("updated", "")
    upd_iso = updated[:10] or today
    files = {}
    t0 = re.search(r"<title>(.*?)</title>", src, re.S).group(1)
    d0 = re.search(r'<meta name="description" content="([^"]*)', src).group(1)
    files["index.html"] = page(src, live, live, None, SITE + "/", html.unescape(t0), html.unescape(d0), "", updated)
    urls = [SITE + "/"]
    for c, s, t, h1, desc in CATS:
        if not any(x["cat"] == c for x in live):
            continue
        files[f"{s}/index.html"] = page(src, live, live, c, f"{SITE}/{s}/", t + " · 优惠雷达 · 生活404", desc, h1, updated)
        urls.append(f"{SITE}/{s}/")
    files["sitemap.xml"] = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(
        f"  <url><loc>{u}</loc><lastmod>{upd_iso}</lastmod><changefreq>daily</changefreq></url>\n" for u in urls) + "</urlset>\n"
    files["robots.txt"] = f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n"
    for f, c in files.items():
        p = os.path.join(out, f)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p + ".tmp", "w", encoding="utf-8").write(c)
        os.replace(p + ".tmp", p)
    print("ok", len(live), "items,", len(urls), "pages")


if __name__ == "__main__":
    main()
