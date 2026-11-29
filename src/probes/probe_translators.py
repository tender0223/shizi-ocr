# -*- coding: utf-8 -*-
"""验证 translators 库：多引擎实际翻译测试"""
import translators as ts

for engine in ['bing', 'alibaba', 'sogou', 'youdao', 'baidu']:
    try:
        r = ts.translate_text('hello world, nice to meet you',
                              translator=engine,
                              to_language='zh-CN')
        print('[%s] OK: %s' % (engine, r[:40]))
    except Exception as e:
        print('[%s] FAIL: %s' % (engine, repr(e)[:100]))
