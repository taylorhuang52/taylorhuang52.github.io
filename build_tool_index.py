#!/usr/bin/env python3
"""建立 tool-index.json：掃描各專案的子頁面，擷取「預期匯入的檔名」與關鍵字，供入口網站比對。
用法：python build_tool_index.py [--repos names.txt] [--out tool-index.json]
未指定 --repos 時以 GitHub API 列出 OWNER 的 public repos（可用環境變數 GITHUB_TOKEN 提高額度）。"""
import re,json,sys,os,collections,urllib.request,urllib.parse,concurrent.futures as cf
OWNER='taylorhuang52'
def arg(k,d=None):return sys.argv[sys.argv.index(k)+1] if k in sys.argv else d
def get(u,cap=6_000_000,hdr=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(u,headers=hdr or {'User-Agent':'tool-index'}),timeout=40) as r:return r.read(cap).decode('utf-8','ignore')
    except Exception:return ''
def repo_names():
    f=arg('--repos')
    if f:return [l.strip() for l in open(f,encoding='utf-8') if l.strip()]
    h={'User-Agent':'tool-index'};t=os.environ.get('GITHUB_TOKEN')
    if t:h['Authorization']='Bearer '+t
    j=json.loads(get(f'https://api.github.com/users/{OWNER}/repos?per_page=100',hdr=h) or '[]')
    return [r['name'] for r in j if not r.get('fork') and r['name'].lower()!=f'{OWNER}.github.io'.lower()]
EXT=r'(?:xlsx|xlsm|xls|csv)'
FN=re.compile(r'([A-Za-z\u4e00-\u9fff][A-Za-z0-9_\-\u4e00-\u9fff]{2,60}?)((?:[_\-]?(?:\*|yyyymmdd(?:hhmmss)?|YYYYMMDD(?:HHMMSS)?|\d{6,14}|\{[^}\n]{1,30}\}|\$\{[^}\n]{1,60}\}|[xX]{4,}|<[^>\n]{1,20}>))*)\.('+EXT+r')(?![A-Za-z0-9])')
OUT=re.compile(r'(writeFile|saveAs|download|filename|fileName|\.name\s*=|Content-Disposition|匯出|下載|輸出|export)',re.I)
STOP={'accept','file','data','test','sheet','worksheet','microsoft_excel_worksheet','input','output','example','raw','date','merged'}
KW=re.compile(r'\b[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+\b|\b[A-Z][a-z]+(?:[A-Z][a-z0-9]+)+\b')
FILEIN=re.compile(r'type\s*=\s*["\']?file',re.I)
compact=lambda s:re.sub(r'[^a-z0-9\u4e00-\u9fff]+','',s.lower())
def stems(t):
    c=collections.Counter()
    for m in FN.finditer(t):
        s=m.group(1).strip('_-')
        if len(compact(s))<6 or re.fullmatch(r'[0-9_\-]+',s) or s.lower() in STOP:continue
        c[(s,'o' if OUT.search(t[max(0,m.start()-70):m.start()]) else 'i')]+=1
    return c
def title(t):
    m=re.search(r'<title>(.*?)</title>',t,re.S);return re.sub(r'\s+',' ',m.group(1)).strip()[:80] if m else ''
def crawl(n):
    q=urllib.parse.quote(n)
    for b in('main','master'):
        raw=f'https://raw.githubusercontent.com/{OWNER}/{q}/{b}/';idx=get(raw+'index.html')
        if idx:break
    else:return None
    links=[urllib.parse.unquote(h) for h in re.findall(r'href="([^"#]+\.html)"',idx) if not h.startswith(('http','../','/'))]
    try:  # 以 API 取得實際檔案清單（比靜態首頁即時）；失敗則沿用首頁連結
        h={'User-Agent':'tool-index'};tk=os.environ.get('GITHUB_TOKEN')
        if tk:h['Authorization']='Bearer '+tk
        api=json.loads(get(f'https://api.github.com/repos/{OWNER}/{q}/contents/',hdr=h) or 'null')
        if isinstance(api,list):
            fl=[x['name'] for x in api if x.get('type')=='file' and re.search(r'\.html?$',x['name'],re.I) and x['name'].lower()!='index.html']
            if fl:links=fl
    except Exception:pass
    pages={l:get(raw+urllib.parse.quote(l)) for l in dict.fromkeys(links)};pages['index.html']=idx
    tot=collections.Counter();pl=[]
    for f,t in pages.items():
        if not t:continue
        c=stems(t);tot.update(c)
        if f!='index.html':pl.append({'f':f,'t':title(t),'x':1 if FILEIN.search(t) else 0,'in':sorted({s for (s,k),v in c.items() if k=='i'})[:10]})
    ins=[s for (s,k),v in sorted(tot.items(),key=lambda x:-x[1]) if k=='i'][:25]
    np_=len(pl);nt=sum(p['x'] for p in pl)
    if not pl and FILEIN.search(idx):nt=1
    return {'name':n,'in':ins,'np':np_,'nt':nt,'pages':pl[:40],'_txt':'\n'.join(t.lower() for t in pages.values())}
if __name__=='__main__':
    names=repo_names()
    with cf.ThreadPoolExecutor(8) as ex:res=[r for r in ex.map(crawl,names) if r]
    vocab={}
    for r in res:
        for st in r['in']:vocab.setdefault(compact(st),st)
    for r in res:
        m={}
        for k,st in vocab.items():
            n=r['_txt'].count(st.lower())+(r['_txt'].count(st.lower().replace('_','')) if '_' in st else 0)
            if n>=2:m[st]=n
        r['mentions']=dict(sorted(m.items(),key=lambda x:-x[1])[:20]);del r['_txt']
    from datetime import datetime,timezone
    out={'built':datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),'repos':res}
    json.dump(out,open(arg('--out','tool-index.json'),'w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
    print('repos',len(res),'with input filenames',sum(1 for r in res if r['in']))
