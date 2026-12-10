"""Read only the user-supplied public document, using its published pagination API."""
import urllib.request,urllib.parse,http.cookiejar,json,pathlib
P=pathlib.Path('reports/single_board_2026-12-09'); BASE='https://wcnucfj0ewmg.feishu.cn'; ID='OpqodJBo4oROIfxO8tUcxvzvn5f'
o=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()));o.addheaders=[('User-Agent','Mozilla/5.0'),('Referer',BASE+'/docx/'+ID)]
s=o.open(BASE+'/docx/'+ID,timeout=30).read().decode();i=s.index('clientVars: Object(')+len('clientVars: Object(');d=json.JSONDecoder().raw_decode(s[i:])[0]['data'];blocks=dict(d['block_map']);todo=d.get('next_cursors',[]) or ([d['cursor']] if d['has_more'] else []);seen=set()
while todo:
 cursor=todo.pop(0)
 if cursor in seen:continue
 seen.add(cursor)
 u=BASE+'/space/api/docx/pages/client_vars?'+urllib.parse.urlencode(dict(id=ID,limit=200,cursor=cursor))
 r=json.load(o.open(u,timeout=30))
 if r.get('code'):raise RuntimeError(str({k:r.get(k) for k in ['code','msg']}))
 x=r['data'];blocks.update(x['block_map']);print('Fetched blocks',len(blocks),flush=True)
 todo.extend(x.get('next_cursors',[]) or ([x['cursor']] if x.get('has_more') else []))
(P/'feishu_blocks.json').write_text(json.dumps(blocks,ensure_ascii=False,indent=2))
print('Total',len(blocks))
