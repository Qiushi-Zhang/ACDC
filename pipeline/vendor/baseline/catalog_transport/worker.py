from html.parser import HTMLParser
PREVIEW_BYTES=6000
def preview(data,limit=PREVIEW_BYTES):
    if len(data)<=limit: return data.decode(errors='replace'),0
    omitted=len(data)-limit
    return (data[:limit//2].decode(errors='replace')+'\n[... '+str(omitted)+' bytes omitted; full output remains in the log ...]\n'+data[-(limit-limit//2):].decode(errors='replace')),omitted
class Text(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.links=[]; self.skip=0
    def handle_starttag(self,t,a):
        if t in ('script','style'): self.skip+=1
        if t=='a':
            d=dict(a)
            if d.get('href'): self.links.append(d['href'])
    def handle_endtag(self,t):
        if t in ('script','style'): self.skip=max(0,self.skip-1)
    def handle_data(self,d):
        if not self.skip and d.strip(): self.parts.append(d.strip())
