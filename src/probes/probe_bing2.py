# -*- coding: utf-8 -*-
"""必应翻译 v2 探测：完整 cookie 流程 + 更稳的参数提取"""
import urllib.request
import urllib.parse
import re
import json
import http.cookiejar

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}


def make_opener():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def bing_www(text='hello world'):
    op = make_opener()
    # 1. 访问 translator 页面拿参数 + cookie
    req = urllib.request.Request('https://www.bing.com/translator', headers=UA)
    html = op.open(req, timeout=20).read().decode('utf-8', 'ignore')
    open(r'D:\agent\项目\shizi-ocr-poc\download\bing_translator.html', 'w', encoding='utf-8').write(html)
    ig = re.search(r'IG:"([^"]+)"', html)
    iid = re.search(r'iIid="([^"]+)"', html) or re.search(r'IID=serp[^&"\']+', html) or re.search(r'"IID":"([^"]+)"', html) or re.search(r'data-iid="([^"]+)"', html)
    key = re.search(r'params_AbusePreventionHelper\s*=\s*\[([^\],]+),([^\],]+),\s*"([^"]+)"\]', html)
    print('IG:', ig.group(1) if ig else None)
    print('IID:', iid.group(1) if iid else None)
    print('key:', (key.group(1), key.group(3)) if key else None)
    print('html len:', len(html))
    # 兜底：在 js 里搜 token 字段
    tok = re.search(r'"token":"([^"]{6,})"', html)
    print('token in html:', tok.group(1)[:20] if tok else None)
    if not ig:
        return
    if not key:
        # 2. 试着拉页面的翻译 js 找 abuse prevention 参数
        jsurls = re.findall(r'src="(//[^"]*bing[^"]*\.js[^"]*)"', html)[:5]
        print('js candidates:', jsurls)
        return
    url = 'https://www.bing.com/ttranslatev3?IG=%s&IID=translator.5023' % ig.group(1)
    body = 'fromLang=auto-detect&text=%s&toLang=zh-Hans&token=%s&key=%s' % (
        urllib.parse.quote(text), key.group(3), key.group(1))
    req2 = urllib.request.Request(url, data=body.encode(),
                                  headers=dict(UA, **{'Referer': 'https://www.bing.com/translator'}))
    r2 = op.open(req2, timeout=20).read().decode('utf-8', 'ignore')
    print('resp:', r2[:300])
    try:
        j = json.loads(r2)
        if isinstance(j, list) and j and 'translations' in j[0]:
            print('翻译结果:', j[0]['translations'][0]['text'])
    except Exception:
        pass


if __name__ == '__main__':
    bing_www()
