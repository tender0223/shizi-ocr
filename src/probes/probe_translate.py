# -*- coding: utf-8 -*-
"""探测多个免费翻译 web 接口"""
import urllib.request
import urllib.parse
import json

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}


def youdao_old(text='hello world'):
    """有道老 translate 端点（无签名）"""
    try:
        url = 'https://fanyi.youdao.com/translate?doctype=json&type=AUTO&i=%s' % urllib.parse.quote(text)
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=15).read().decode('utf-8', 'ignore')
        j = json.loads(r)
        if j.get('errorCode') == 0:
            parts = [seg['tgt'] for seg in j['translateResult'][0]]
            print('youdao-old OK:', ''.join(parts))
            return True
        print('youdao-old resp:', r[:200])
    except Exception as e:
        print('youdao-old err:', repr(e))
    return False


def baidu_dict_api(text='hello'):
    """百度简单查询端点探测"""
    try:
        url = 'https://fanyi.baidu.com/transapi?from=auto&to=zh&query=%s' % urllib.parse.quote(text)
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=15).read().decode('utf-8', 'ignore')
        print('baidu resp head:', r[:200])
    except Exception as e:
        print('baidu err:', repr(e))


def bing_www(text='hello world'):
    """www.bing.com/translator 流程探测"""
    try:
        req = urllib.request.Request('https://www.bing.com/translator', headers=UA)
        html = urllib.request.urlopen(req, timeout=15).read().decode('utf-8', 'ignore')
        ig = re.search(r'params_AbusePreventionHelper[^{]*{([^}]+)}', html)
        import re as _re
        ig2 = _re.search(r'IG:"([^"]+)"', html)
        iid = _re.search(r'IID=([^&"]+)', html)
        srid = _re.search(r'SRID="?([^&",]+)', html)
        print('www IG:', ig2.group(1) if ig2 else None, '| IID:', iid.group(1) if iid else None,
              '| SRID:', srid.group(1) if srid else None)
        key = _re.search(r'params_AbusePreventionHelper=\[(\d+),(\d+),"([^"]+)"\]', html)
        print('abuse key found:', bool(key))
        if not (ig2 and key):
            print('FAIL: 参数不全')
            return
        import time as _t
        url = 'https://www.bing.com/ttranslatev3?IG=%s&IID=%s.%s' % (ig2.group(1), iid.group(1) if iid else '1', srid.group(1) if srid else '2')
        body = 'fromLang=auto-detect&text=%s&toLang=zh-Hans&token=%s&key=%s' % (
            urllib.parse.quote(text), key.group(3), key.group(1))
        req2 = urllib.request.Request(url, data=body.encode(),
                                      headers=dict(UA, **{'Referer': 'https://www.bing.com/translator'}))
        r2 = urllib.request.urlopen(req2, timeout=15).read().decode('utf-8', 'ignore')
        print('bing www resp:', r2[:300])
        j = json.loads(r2)
        if isinstance(j, list) and j:
            print('翻译结果:', j[0].get('translations', [{}])[0].get('text'))
    except Exception as e:
        print('bing-www err:', repr(e))


if __name__ == '__main__':
    import re
    youdao_old()
    print('---')
    bing_www()
    print('---')
    baidu_dict_api()
