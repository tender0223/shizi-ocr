# -*- coding: utf-8 -*-
"""探测必应翻译 web 接口可用性（无需密钥的免费接口）"""
import urllib.request
import urllib.parse
import re
import json

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}


def bing_probe():
    try:
        req = urllib.request.Request('https://cn.bing.com/', headers=UA)
        html = urllib.request.urlopen(req, timeout=15).read().decode('utf-8', 'ignore')
        ig = re.search(r'IG:"([^"]+)"', html)
        srid = re.search(r'SRID="([^"]+)"', html)
        iid = re.search(r'IID=([^&"]+)', html)
        print('IG:', ig.group(1) if ig else None)
        print('SRID:', srid.group(1) if srid else None)
        print('IID:', iid.group(1) if iid else None)
        if not ig:
            print('FAIL: 未找到 IG 参数')
            return
        url = 'https://cn.bing.com/ttranslatev3?IG=%s&IID=%s.%s' % (
            ig.group(1), iid.group(1) if iid else '1', srid.group(1) if srid else '1')
        body = 'fromLang=auto-detect&text=%s&toLang=zh-Hans&token=&key=' % urllib.parse.quote('hello world')
        req2 = urllib.request.Request(url, data=body.encode(),
                                      headers=dict(UA, **{'Referer': 'https://cn.bing.com/'}))
        r2 = urllib.request.urlopen(req2, timeout=15).read().decode('utf-8', 'ignore')
        print('translate resp:', r2[:400])
        j = json.loads(r2)
        if isinstance(j, list) and j:
            print('翻译结果:', j[0].get('translations', [{}])[0].get('text'))
    except Exception as e:
        print('bing err:', repr(e))


if __name__ == '__main__':
    bing_probe()
