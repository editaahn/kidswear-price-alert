#!/usr/bin/env python3
"""Mac local, bounded 20-product PoC. Python stdlib + macOS curl only.
Usage: python3 collect.py --stage pilot|collect|refresh --output PATH
No login, cart, private endpoints, redirects, automatic retry, or stock-count inference.
"""
import argparse, datetime as dt, hashlib, html, json, pathlib, platform, re, subprocess, time, urllib.parse, urllib.robotparser
from html.parser import HTMLParser
BASE='https://www.happylandmall.com/'
UA='KidswearPoC-Diagnostic/1.0'
class Node:
    def __init__(self,tag='',attrs=(),parent=None): self.tag=tag; self.a=dict(attrs); self.parent=parent; self.children=[]
    def all(self,tag=None,cls=None,**attrs):
        out=[]
        for c in self.children:
            if isinstance(c,Node):
                if (not tag or c.tag==tag) and (not cls or cls in c.a.get('class','').split()) and all(c.a.get(k)==v for k,v in attrs.items()): out.append(c)
                out.extend(c.all(tag,cls,**attrs))
        return out
    def text(self): return re.sub(r'\s+',' ',''.join(c if isinstance(c,str) else (' '+c.text()+' ' if c.tag not in ('script','style') else '') for c in self.children)).strip()
class Tree(HTMLParser):
    def __init__(self,s): super().__init__(convert_charrefs=True); self.root=Node();self.current=self.root;self.feed(s)
    def handle_starttag(self,t,a):
        n=Node(t,a,self.current);self.current.children.append(n)
        if t not in ('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'):self.current=n
    def handle_endtag(self,t):
        c=self.current
        while c.parent:
            if c.tag==t:self.current=c.parent;return
            c=c.parent
    def handle_data(self,s):self.current.children.append(s)
def now():return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat()
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def first(nodes):return nodes[0] if nodes else None
def money(s):
    m=re.search(r'[\d,]+',s or '');return int(m.group().replace(',','')) if m else None

def candidates(body):
    root=Tree(body).root; out=[]
    for n in root.all('strong',cls='item_name'):
        if '[압소바]' not in n.text():continue
        li=n.parent
        while li.parent and li.tag!='li':li=li.parent
        links=[a.a['href'] for a in li.all('a') if re.search(r'goods_view.php\?goodsNo=\d+',a.a.get('href',''))]
        if not links:continue
        url=urllib.parse.urljoin(BASE,html.unescape(links[0]));gid=urllib.parse.parse_qs(urllib.parse.urlparse(url).query)['goodsNo'][0]
        if gid in [x['goods_no'] for x in out]:continue
        price=first(li.all('strong',cls='item_price'))
        out.append({'goods_no':gid,'name':n.text(),'listing_price_krw':money(price.text()) if price else None,'url':BASE+'goods/goods_view.php?goodsNo='+gid})
    return out[:20]

def parse(body,url):
    root=Tree(body).root; form=first(root.all('form',id='frmView')); info={}; evidence={}
    for dl in root.all('dl'):
        term=first(dl.all('dt'));desc=first(dl.all('dd'))
        if term and desc and term.text() in ('정가','판매가','모델명','쿠폰적용가'):info[term.text()]=desc.text()
    specs={}
    for tr in root.all('tr'):
        th=first(tr.all('th'));td=first(tr.all('td'))
        if th and td and th.text() in ('제품 소재','색상','치수','제조사(수입자/병행수입)','제조국','제조연월'):specs[th.text()]=td.text()
    titles=root.all('div',cls='item_detail_tit');title=first(titles[0].all('h3')) if titles else None
    name=title.text() if title else None
    selects=form.all('select',name='optionSnoInput') if form else []
    buy=form.all('button',cls='btn_add_order') if form else []
    options=[]
    for sel in selects:
        for op in sel.all('option'):
            value=op.a.get('value','');label=op.text()
            if not value:continue
            disabled='disabled' in op.a or 'disabled' in sel.a
            sold=bool(re.search(r'품절|sold\s*out',label,re.I))
            core=re.sub(r'\s*\[?품절\]?.*$','',label).strip()
            parts=core.split(':');size=parts[-1].strip() if len(parts)>1 else None;color=':'.join(parts[:-1]).strip() if len(parts)>1 else None
            # Encoded numeric values are NOT treated as real inventory counts.
            addon=value.split('||')[1] if '||' in value else None
            addon=int(addon) if addon and re.fullmatch(r'-?\d+',addon) else None
            state='sold_out_displayed' if sold else ('unavailable_selection' if disabled else ('selectable_displayed' if buy else 'unknown'))
            options.append({'label':label,'color':color,'size':size,'state':state,'option_id':value.split('||')[0],'additional_price_krw_candidate':addon,'evidence':{'disabled_attribute':disabled,'soldout_label':sold,'buy_button_present':bool(buy)}})
    o90=[x for x in options if x['size']=='90']
    if o90:state90='selectable_displayed' if any(x['state']=='selectable_displayed' for x in o90) else ('sold_out_displayed' if all(x['state']=='sold_out_displayed' for x in o90) else 'unknown')
    else:state90='not_offered' if options and all(x['size'] is not None for x in options) else 'unknown'
    return {'url':url,'brand':'압소바','name':name,'sku':info.get('모델명'),'list_price_krw':money(info.get('정가')),'sale_price_krw':money(info.get('판매가')),'coupon_price_display_text':info.get('쿠폰적용가'),'material_raw':specs.get('제품 소재'),'colors_raw':specs.get('색상'),'sizes_raw':specs.get('치수'),'manufacturer':specs.get('제조사(수입자/병행수입)'),'country_of_origin':specs.get('제조국'),'manufactured_at_raw':specs.get('제조연월'),'options':options,'size90_status':state90,'size90_options':o90,'checkout_verified':False,'price_scope':'displayed base sale price; coupons, option surcharge, shipping excluded','evidence':{'name':'div.item_detail_tit h3','prices':'dl dt label + dd','specs':'table tr th + td','options':'form#frmView select[name=optionSnoInput] option'}}

class Collector:
    def __init__(self,out):
        self.out=out;self.last=0;self.delay=10;self.rp=None
        ledger=out/'requests.jsonl'
        if ledger.exists() and ledger.read_text().strip():
            previous=json.loads(ledger.read_text().splitlines()[-1])
            age=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(previous['observed_at'])).total_seconds()-previous['elapsed_seconds']
            self.last=time.monotonic()-max(0,age)
    def get(self,url,label,policy=False):
        if urllib.parse.urlparse(url).netloc!='www.happylandmall.com':raise RuntimeError('unapproved host')
        if not policy and (not self.rp or not self.rp.can_fetch(UA,url)):raise RuntimeError('robots policy disallows')
        time.sleep(max(0,self.delay-(time.monotonic()-self.last)))
        raw=self.out/'raw'; raw.mkdir(exist_ok=True);bp=raw/(label+'.html');hp=raw/(label+'.headers.txt')
        start=time.monotonic();timestamp=now()
        c=subprocess.run(['/usr/bin/curl','--silent','--show-error','--connect-timeout','10','--max-time','25','--max-filesize','2000000','--proto','=https','--user-agent',UA,'--dump-header',str(hp),'--output',str(bp),'--write-out','%{json}',url],capture_output=True,text=True)
        self.last=time.monotonic()
        try:m=json.loads(c.stdout)
        except ValueError:m={}
        headers=hp.read_text(errors='replace') if hp.exists() else ''
        headers='\n'.join(l for l in headers.splitlines() if not l.lower().startswith('set-cookie:'));hp.write_text(headers)
        body=bp.read_text(encoding='utf-8',errors='replace') if bp.exists() else ''
        r={'url':url,'observed_at':timestamp,'http_status':m.get('http_code'),'curl_exit_code':c.returncode,'error':c.stderr.strip() or None,'elapsed_seconds':round(time.monotonic()-start,3),'bytes':bp.stat().st_size if bp.exists() else 0,'tls_verify_result':m.get('ssl_verify_result'),'response_chain':[l for l in headers.splitlines() if l.startswith('HTTP/') or l.lower().startswith('location:')],'raw_file':str(bp.relative_to(self.out)),'sha256':hashlib.sha256(bp.read_bytes() if bp.exists() else b'').hexdigest()}
        with (self.out/'requests.jsonl').open('a') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
        if c.returncode or m.get('http_code')!=200:raise RuntimeError(json.dumps(r,ensure_ascii=False))
        if re.search(r'<title[^>]*>[^<]*(접근.?제한|access denied|captcha)',body,re.I):raise RuntimeError('restriction page; stop')
        print(json.dumps({'event':'fetched','label':label,'status':r['http_status'],'seconds':r['elapsed_seconds']},ensure_ascii=False),flush=True)
        return r,body
    def policy(self,fresh):
        if fresh:
            r,b=self.get(BASE+'robots.txt','robots',True)
            if '<html' in b.lower():raise RuntimeError('robots returned HTML')
        else:
            path=self.out/'raw/robots.html'
            if not path.exists() or time.time()-path.stat().st_mtime>3600:
                _,b=self.get(BASE+'robots.txt','robots',True)
            else:b=path.read_text()
        self.rp=urllib.robotparser.RobotFileParser();self.rp.parse(b.splitlines())
        self.delay=max(10,self.rp.crawl_delay(UA) or 0,self.rp.crawl_delay('ChatGPT-User') or 0)

def main():
    a=argparse.ArgumentParser();a.add_argument('--stage',choices=['pilot','collect','refresh'],required=True);a.add_argument('--output',required=True);args=a.parse_args();out=pathlib.Path(args.output);out.mkdir(parents=True,exist_ok=True)
    c=Collector(out); start=time.monotonic();summaryfile=out/'run.json'
    run=json.loads(summaryfile.read_text()) if summaryfile.exists() else {'started_at':now(),'environment':platform.platform(),'python':platform.python_version(),'transport':'local macOS /usr/bin/curl; verified TLS','user_agent':UA,'stages':{}}
    try:
        c.policy(args.stage=='pilot')
        if args.stage=='pilot':
            _,body=c.get(BASE,'homepage');items=candidates(body);write(out/'candidates.json',items)
            print(json.dumps({'candidate_count':len(items)},ensure_ascii=False),flush=True)
        items=json.loads((out/'candidates.json').read_text())
        if len(items)<20: print('WARNING: fewer than 20 discoverable candidates',flush=True)
        products=json.loads((out/'products.json').read_text()) if (out/'products.json').exists() else []
        observations=json.loads((out/'refresh.json').read_text()) if (out/'refresh.json').exists() else []
        for item in (items[:2] if args.stage=='pilot' else items):
            gid=item['goods_no'];target=observations if args.stage=='refresh' else products
            if any(x['goods_no']==gid for x in target):continue
            r,body=c.get(item['url'],args.stage+'_'+gid);p=parse(body,item['url']);p.update(goods_no=gid,observed_at=r['observed_at'],http=r)
            if not p['sku'] or not p['name'] or p['sale_price_krw'] is None:raise RuntimeError('required product parse failed; stop for inspection')
            if args.stage=='refresh':
                old=next(x for x in products if x['goods_no']==gid)
                p={'goods_no':gid,'sku':p['sku'],'observed_at':p['observed_at'],'sale_price_krw':p['sale_price_krw'],'options':p['options'],'size90_status':p['size90_status'],'size90_options':p['size90_options'],'price_changed':old['sale_price_krw']!=p['sale_price_krw'],'options_changed':[(x['label'],x['state']) for x in old['options']]!=[(x['label'],x['state']) for x in p['options']],'http':r}
            target.append(p);write(out/('refresh.json' if args.stage=='refresh' else 'products.json'),target)
            print(json.dumps({'event':'parsed','count':len(target),'sku':p['sku'],'price':p['sale_price_krw'],'size90':p['size90_status']},ensure_ascii=False),flush=True)
        run['stages'][args.stage]={'completed_at':now(),'duration_seconds':round(time.monotonic()-start,2),'records':len(observations if args.stage=='refresh' else products),'status':'complete'}
    except Exception as e:
        run['stages'][args.stage]={'completed_at':now(),'duration_seconds':round(time.monotonic()-start,2),'status':'stopped','error':str(e)};raise
    finally:write(summaryfile,run)
if __name__=='__main__':main()
