import json,pathlib,urllib.parse
p=pathlib.Path('reports/single_board_2026-12-09');b=json.load(open(p/'feishu_blocks.json'));seen=set();missing=[];out=[]
def walk(k):
 if k in seen:return
 seen.add(k)
 if k not in b:missing.append(k);return
 v=b[k]['data'];t=v['type'];txt=v.get('text',{});s=''.join(txt.get('initialAttributedTexts',{}).get('text',{}).values())
 if s:out.append(t+': '+s)
 for pair in txt.get('apool',{}).get('numToAttrib',{}).values():
  if any('http' in str(x) for x in pair):out.append('LINK '+urllib.parse.unquote(str(pair)))
 if t in ['image','file','video','iframe','code','synced_reference']:out.append(t.upper()+' '+k+' '+json.dumps({x:y for x,y in v.items() if x not in ['comments','revisions','author','text']},ensure_ascii=False))
 if t=='table':
  for row in v.get('rows_id',[]):
   for col in v.get('columns_id',[]):
    cell=v['cell_set'].get(row+col)
    if cell:walk(cell['block_id'])
 for c in v.get('children',[]):walk(c)
walk('OpqodJBo4oROIfxO8tUcxvzvn5f')
(p/'feishu_full_text.txt').write_text('\n'.join(out));print('visited',len(seen),'missing',missing)
print('\n'.join(x for x in out if not x.startswith('IMAGE')))
