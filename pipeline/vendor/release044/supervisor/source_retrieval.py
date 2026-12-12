"""Independent, bounded public-source retrieval and hash-bound text bundles.

No credentials, cookies, provider APIs or designer-generated source files.
Network bytes, redirects, text extraction and exact excerpt spans are retained.
Fetch identity is durably claimed before dispatch; failures are not retried by
the evidence interpreter. HTML is documentary text, not browser-rendered proof.
"""
import base64,codecs,http.client,ipaddress,json,re,socket,ssl,subprocess,sys,time
from datetime import datetime,timezone
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit,urljoin
from .loop import Journal,canonical,digest

VERSION='public-source-retrieval-2'
MAX_BYTES=8_000_000

class RetrievalUnavailable(RuntimeError):
    """Expected public network failure, never an integrity/parsing exception."""
    pass


def public_url(url):
    p=urlsplit(url)
    if p.scheme!='https' or not p.hostname or p.username is not None or p.password is not None or p.port not in (None,443):
        raise ValueError('Public HTTPS URL without user credentials required')
    # A fragment selects content within the same public document. Preserve it
    # in provenance; fetch_native builds the HTTP target from path/query only.
    # Scheme, authority, credentials, port and public-address checks still apply.
    if p.hostname.lower()=='localhost' or p.hostname.lower().endswith(('.localhost','.local')):raise ValueError('Local source is not independent public evidence')
    try:
        address=ipaddress.ip_address(p.hostname)
        if not address.is_global:raise ValueError('Nonpublic source address')
    except ValueError as exc:
        if str(exc)=='Nonpublic source address':raise
    return p


class PinnedHTTPS(http.client.HTTPSConnection):
    def connect(self):
        addresses=socket.getaddrinfo(self.host,self.port,type=socket.SOCK_STREAM)
        ips=sorted({r[4][0] for r in addresses},key=lambda ip:(ipaddress.ip_address(ip).version,ip))
        if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):raise ValueError('Source DNS includes nonpublic address')
        # Connect to the address just validated, retaining TLS hostname checks.
        sock=socket.create_connection((ips[0],self.port),self.timeout)
        self.sock=self._context.wrap_socket(sock,server_hostname=self.host)


def fetch_native(url,timeout):
    end=time.monotonic()+timeout;chain=[];original=url
    for hop in range(6):
        p=public_url(url);remaining=end-time.monotonic()
        if remaining<=0:raise TimeoutError('Retrieval deadline')
        connection=PinnedHTTPS(p.hostname,443,timeout=min(15.,remaining),context=ssl.create_default_context())
        path=p.path or '/'
        if p.query:path+='?'+p.query
        try:
            connection.request('GET',path,headers={'User-Agent':'MechAscent-Evidence/1.0','Accept':'text/html,text/plain;q=0.9','Accept-Encoding':'identity','Connection':'close'})
            response=connection.getresponse();status=response.status
            if status in (301,302,303,307,308):
                location=response.getheader('Location')
                if not location:raise ValueError('Redirect without target')
                target=urljoin(url,location);public_url(target);chain.append(dict(url=url,status=status,location=target));url=target;continue
            if status!=200:raise RuntimeError('Public source HTTP status '+str(status))
            if response.getheader('Content-Encoding','identity').lower() not in ('identity',''):raise ValueError('Unexpected encoded source body')
            length=response.getheader('Content-Length')
            if length and int(length)>MAX_BYTES:raise ValueError('Source exceeds bounded byte limit')
            raw=response.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise ValueError('Source exceeds bounded byte limit')
            return dict(source_url=original,final_url=url,redirects=chain,http_status=status,
                content_type=response.getheader('Content-Type',''),body_base64=base64.b64encode(raw).decode(),
                fetched_at=datetime.now(timezone.utc).isoformat(),transport='TLS-verified pinned-public-address HTTPS, no cookies or auth')
        finally:connection.close()
    raise ValueError('Redirect limit exhausted')


def fetch(url,deadline):
    public_url(url);remaining=deadline-time.monotonic()
    if remaining<=0:raise TimeoutError('Retrieval deadline before dispatch')
    root=Path(__file__).resolve().parents[1]
    # A separate process makes DNS and slow-drip reads subject to one hard
    # deadline. It receives only this public URL and no ambient environment.
    result=subprocess.run([sys.executable,'-m','supervisor.source_retrieval','--worker'],
        input=canonical(dict(url=url,timeout=min(60.,remaining))),capture_output=True,text=True,
        cwd=root,env={'PATH':'/usr/bin:/bin','PYTHONPATH':str(root)},timeout=min(60.,remaining))
    if result.returncode:
        error=result.stderr.strip()
        if error.startswith(('TimeoutError:', 'ConnectionError:', 'gaierror:', 'SSLError:', 'ConnectionResetError:', 'RemoteDisconnected:')) or error.startswith('RuntimeError: Public source HTTP status '):
            raise RetrievalUnavailable('Source fetch failed: '+error[-300:])
        raise RuntimeError('Source fetch failed: '+error[-300:])
    return json.loads(result.stdout)


class DocumentaryHTML(HTMLParser):
    IGNORE={'script','style','template','svg','canvas'}
    BLOCK={'p','div','tr','table','section','article','h1','h2','h3','h4','ul','ol','li','dl','dt','dd','br'}
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.ignored=[]
    def handle_starttag(self,tag,attrs):
        if self.ignored:self.ignored.append(tag) if tag not in {'br','img','hr','input','meta','link'} else None;return
        d=dict(attrs)
        if tag in self.IGNORE or 'hidden' in d or d.get('aria-hidden')=='true':self.ignored.append(tag);return
        if tag in self.BLOCK:self.parts.append('\n\n')
        elif tag in ('th','td'):self.parts.append(' | ')
    def handle_endtag(self,tag):
        if self.ignored:
            if tag in self.ignored:
                while self.ignored:
                    if self.ignored.pop()==tag:break
            return
        if tag in self.BLOCK:self.parts.append('\n\n')
    def handle_data(self,data):
        if not self.ignored:self.parts.append(data)


def documentary_text(raw,content_type):
    media=content_type.split(';')[0].strip().lower()
    if media in ('application/rss+xml','application/xml','text/xml'):
        if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():raise ValueError('External/entity-bearing XML is unsupported')
        import xml.etree.ElementTree as ET
        document=ET.fromstring(raw)
        if document.tag!='rss':raise ValueError('Only documentary RSS search feeds are supported')
        return '\n\n'.join(' '.join(e.itertext()).strip() for e in document.findall('./channel/item'))
    if media not in ('text/plain','text/html','application/xhtml+xml'):raise ValueError('Unsupported source content type; no text evidence invented')
    match=re.search(r'charset\s*=\s*["\']?([\w-]+)',content_type,re.I);encoding=match.group(1) if match else 'utf-8'
    codecs.lookup(encoding);decoded=raw.decode(encoding,errors='strict')
    if media!='text/plain':
        parser=DocumentaryHTML();parser.feed(decoded);parser.close();decoded=''.join(parser.parts)
    lines=[re.sub(r'[\t \r\f\v]+',' ',line).strip() for line in decoded.split('\n')]
    text=re.sub(r'\n{3,}','\n\n','\n'.join(lines)).strip()
    if not text:raise ValueError('No independently retrieved documentary text')
    return text


def excerpt(text,sku,limit_bytes=85000):
    if len(text.encode())<=limit_bytes:return text,[[0,len(text)]]
    hits=list(re.finditer(r'(?<![\w-])'+re.escape(sku)+r'(?![\w-])',text,re.I))
    if not sku or not hits:raise ValueError('Large source has no exact requested stock identity; no arbitrary truncation')
    spans=[]
    for hit in hits:
        lo=max(0,hit.start()-1800);hi=min(len(text),hit.end()+1800)
        if spans and lo<=spans[-1][1]:spans[-1][1]=max(hi,spans[-1][1])
        else:spans.append([lo,hi])
    value='\n\n'.join(text[a:b] for a,b in spans)
    if len(value.encode())>limit_bytes:raise ValueError('All stock contexts exceed bounded evidence size')
    return value,spans


class Collector:
    def __init__(self,root,fetcher=fetch):
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.journal=Journal(self.root/'retrieval.sqlite');self.fetcher=fetcher
    def acquire(self,request,fields,deadline):
        public_url(request['source_url']);key=digest([VERSION,request['source_url']]);event=self.journal.get(key)
        if event is None:
            if not self.journal.claim(key,'public_source_fetch',dict(source_url=request['source_url'],version=VERSION)):
                raise RuntimeError('Retrieval concurrently claimed; no duplicate dispatch')
            try:
                native=self.fetcher(request['source_url'],deadline)
                if native['source_url']!=request['source_url'] or native['http_status']!=200:raise ValueError('Transport source/status binding differs')
                public_url(native['final_url']);raw=base64.b64decode(native['body_base64'],validate=True)
                if len(raw)>MAX_BYTES:raise ValueError('Transport exceeded byte cap')
                text=documentary_text(raw,native['content_type']);folder=self.root/key;folder.mkdir(exist_ok=False)
                (folder/'body.bin').write_bytes(raw);(folder/'text.txt').write_text(text)
                receipt={k:v for k,v in native.items() if k!='body_base64'}
                receipt.update(status='FETCHED',body_sha256=sha256(raw).hexdigest(),full_text_sha256=sha256(text.encode()).hexdigest(),extractor_version=VERSION)
                (folder/'receipt.json').write_text(canonical(receipt)+'\n')
                self.journal.finish(key,'VALIDATED',dict(directory=key,receipt_sha256=sha256((folder/'receipt.json').read_bytes()).hexdigest()))
            except Exception as exc:
                self.journal.finish(key,'FAILED',dict(error=type(exc).__name__,reason=str(exc)));raise
            event=self.journal.get(key)
        if event['status']!='VALIDATED':raise RuntimeError('Prior retrieval is '+event['status']+'; unchanged failure is not retried')
        folder=self.root/event['payload']['directory'];receipt_path=folder/'receipt.json'
        if sha256(receipt_path.read_bytes()).hexdigest()!=event['payload']['receipt_sha256']:raise ValueError('Stored retrieval receipt changed')
        receipt=json.loads(receipt_path.read_text());raw=(folder/'body.bin').read_bytes();text=(folder/'text.txt').read_text()
        if sha256(raw).hexdigest()!=receipt['body_sha256'] or sha256(text.encode()).hexdigest()!=receipt['full_text_sha256']:raise ValueError('Stored source bytes changed')
        if documentary_text(raw,receipt['content_type'])!=text:raise ValueError('Documentary extraction no longer reproduces source')
        selected,spans=excerpt(text,request['sku']);sid=sha256(selected.encode()).hexdigest()
        bundle_dir=self.root/digest([VERSION,request,fields,sid]);bundle_dir.mkdir(exist_ok=True);(bundle_dir/'source.txt').write_text(selected)
        derived=dict(receipt,text_sha256=sid,excerpt_spans=spans,full_source_directory=key,origin='independent_retrieval')
        bundle=dict(schema='trusted-source-bundle-v1',origin='independent_retrieval',request=request,target_fields=sorted(set(fields)),
            snapshots=[dict(snapshot_id=sid,file='source.txt',source_url=request['source_url'])],receipts=[derived])
        (bundle_dir/'bundle.json').write_text(canonical(bundle)+'\n');return bundle_dir/'bundle.json'

    def source_body(self,bundle_path):
        """Replay a cached original body; no additional network dispatch."""
        bundle_path=Path(bundle_path).resolve()
        if not bundle_path.is_relative_to(self.root):raise ValueError('Bundle outside collector')
        bundle=json.loads(bundle_path.read_text());records=bundle['receipts']
        if len(records)!=1:raise ValueError('One independent original source required')
        derived=records[0];folder=(self.root/derived['full_source_directory']).resolve()
        if not folder.is_relative_to(self.root):raise ValueError('Raw source path escapes collector')
        raw=(folder/'body.bin').read_bytes();receipt=json.loads((folder/'receipt.json').read_text())
        event=self.journal.get(digest([VERSION,bundle['request']['source_url']]))
        if event is None or event['status']!='VALIDATED' or event['payload']['receipt_sha256']!=sha256((folder/'receipt.json').read_bytes()).hexdigest():raise ValueError('Original receipt journal binding changed')
        if any(receipt.get(k)!=derived.get(k) for k in ('body_sha256','source_url','final_url','http_status','content_type','full_text_sha256')):raise ValueError('Derived original-body binding changed')
        if sha256(raw).hexdigest()!=receipt['body_sha256'] or sha256(documentary_text(raw,receipt['content_type']).encode()).hexdigest()!=receipt['full_text_sha256']:raise ValueError('Original source extraction/hash changed')
        return dict(raw=raw,receipt=receipt)


if __name__=='__main__':
    if sys.argv[1:]!=['--worker']:raise SystemExit('Only the bounded collector invokes this module')
    try:
        value=json.loads(sys.stdin.read());print(canonical(fetch_native(value['url'],value['timeout'])))
    except Exception as exc:
        print(type(exc).__name__+': '+str(exc),file=sys.stderr);raise SystemExit(1)
