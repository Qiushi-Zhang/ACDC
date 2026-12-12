"""Read-only allowlisted research. Designer has no IP connectivity of its own."""
import hashlib
import http.client
import ipaddress
import json
import socket
import ssl
import time
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from .worker import Text, preview

class Research:
    def __init__(self, workspace, domains, deadline, cancel):
        self.workspace=Path(workspace); self.domains=set(domains)
        self.deadline=deadline; self.cancel=cancel
        self.refs=self.workspace/'references'; self.refs.mkdir(exist_ok=True)

    def permitted(self, url):
        u=urllib.parse.urlsplit(url)
        if u.scheme!='https' or u.username or u.password or u.port not in (None,443):
            raise ValueError('Only public HTTPS GET on port 443 is permitted')
        h=(u.hostname or '').lower().rstrip('.')
        if h not in self.domains:
            raise ValueError('Domain not permitted: '+h)
        return u,h

    def fetch(self,url,search=False):
        for _ in range(6):
            if self.cancel.is_set(): raise RuntimeError('Cancelled')
            left=self.deadline-time.monotonic()
            if left<=0: raise RuntimeError('Research deadline exceeded')
            u,h=self.permitted(url) if not search else (urllib.parse.urlsplit(url),'www.bing.com')
            if search and (u.hostname!=h or u.scheme!='https' or u.path!='/search'):
                raise ValueError('Search service accepts only the fixed search endpoint')
            addresses=socket.getaddrinfo(h,443,type=socket.SOCK_STREAM)
            if not addresses or any(not ipaddress.ip_address(x[4][0]).is_global for x in addresses):
                raise ValueError('Non-public destination blocked')
            # Pin the checked IP; keep certificate verification and SNI on hostname.
            conn=http.client.HTTPSConnection(h,timeout=min(20,left),context=ssl.create_default_context())
            raw=socket.create_connection(addresses[0][4][:2],timeout=min(20,left))
            conn.sock=ssl.create_default_context().wrap_socket(raw,server_hostname=h)
            try:
                conn.request('GET',urllib.parse.urlunsplit(('', '',u.path or '/',u.query,'')),headers={'User-Agent':'Mozilla/5.0 MechascentResearch/2.0','Accept':'text/html,application/pdf,image/*,*/*;q=0.5','Accept-Encoding':'identity'})
                r=conn.getresponse()
                if r.status in (301,302,303,307,308):
                    url=urllib.parse.urljoin(url,r.getheader('Location',''))
                    if search: raise ValueError('Search redirect blocked')
                    self.permitted(url); continue
                if r.status>=400: raise ValueError('HTTP '+str(r.status)+' from '+h)
                data=r.read(15*1024**2+1)
                if len(data)>15*1024**2: raise ValueError('Download exceeds 15 MiB')
                return data,r.getheader('Content-Type',''),url
            finally: conn.close()
        raise ValueError('Too many redirects')

    def call(self,a):
        event={'time':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'request':a}
        try:
            if a['action']=='search':
                domain=a.get('domain','www.amazon.com')
                if domain not in self.domains: raise ValueError('Search domain is not approved')
                q=a.get('query','')
                if len(q)>600: raise ValueError('Query too long')
                url='https://www.bing.com/search?format=rss&q='+urllib.parse.quote('site:'+domain+' '+q)
                data,mime,final=self.fetch(url,search=True)
                results=[]
                for item in ET.fromstring(data).findall('.//item'):
                    link=item.findtext('link','')
                    try: self.permitted(link)
                    except ValueError: continue
                    if urllib.parse.urlsplit(link).hostname!=domain: continue
                    results.append({'title':item.findtext('title',''),'url':link,'snippet':item.findtext('description','')})
                out={'results':results[:12],'domain':domain,'note':'Only results on the requested approved domain are returned. Empty results are not evidence of product unavailability.'}
            elif a['action']=='open':
                data,mime,final=self.fetch(a['url'])
                h=hashlib.sha256(data).hexdigest()
                ext='.pdf' if 'pdf' in mime else '.png' if 'image/png' in mime else '.jpg' if 'image/' in mime else '.html' if 'html' in mime else '.bin'
                p=self.refs/(h[:20]+ext); p.write_bytes(data)
                out={'url':a['url'],'final_url':final,'retrieved_utc':event['time'],'sha256':h,'mime':mime,'path':'/workspace/references/'+p.name}
                if 'html' in mime or 'text/' in mime:
                    parser=Text();parser.feed(data.decode('utf-8',errors='replace'))
                    plain='\n'.join(parser.parts);tp=p.with_suffix('.txt');tp.write_text(plain)
                    out['text'],out['omitted_bytes']=preview(plain.encode())
                    out['text_path']='/workspace/references/'+tp.name
                    links=[]
                    for x in parser.links:
                        v=urllib.parse.urljoin(final,x)
                        try: self.permitted(v)
                        except ValueError: continue
                        if v not in links:links.append(v)
                    out['links']=links[:50]
                (self.refs/(h[:20]+'.json')).write_text(json.dumps(out,indent=2))
            else:raise ValueError('Unknown web action')
            event['result']={k:v for k,v in out.items() if k not in ('text','results')}
            return out
        except Exception as e:
            event['error']=str(e);return {'error':str(e)}
        finally:
            with (self.refs/'access.jsonl').open('a') as f:f.write(json.dumps(event)+'\n')
