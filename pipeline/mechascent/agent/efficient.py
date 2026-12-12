"""Protocol and tool-transport policy, with no task-specific engineering advice."""
import copy
from .engine import TOOLS, ENVIRONMENT
from .providers import Adapter

COMPACT_THRESHOLD=64000
OPT_TOOLS=copy.deepcopy(TOOLS)
for t in OPT_TOOLS:
    if t['name']=='shell':
        t['description']+=' Output is a 6000-byte head/tail preview, with the complete log on disk. Waits return on new output or exit; yield_seconds defaults to 60 and accepts 0..300.'
    if t['name']=='poll':
        t['description']='Wait for new output or process exit. Returns immediately when either is available. Otherwise wait_seconds is 60..300 (default 60; shorter requests use 60). Waiting uses no model tokens. Full logs remain on disk.'
    if t['name']=='web':
        t['description']+=' Long text is previewed; full page and extracted text are saved for targeted reading.'

OPT_ENVIRONMENT=ENVIRONMENT.replace('- Two simultaneous shell jobs per stage. poll retrieves new output; full logs are under /workspace/.tool-logs.',
    '- Shell jobs persist until completion or their requested timeout. At most two simultaneous jobs are recommended. poll waits for new output or exit, default 60 seconds, maximum 300. Empty running polls never return sooner than 60 seconds. Waiting makes no model calls. Full logs are under /workspace/.tool-logs; long outputs are explicitly abbreviated to 6000 bytes and can be read selectively. Research text has the same preview limit; original pages and extracted text remain on disk.')

class EfficientAdapter(Adapter):
    def payload(self,maximum):
        path,body=super().payload(maximum)
        if self.provider=='openai':
            body['context_management']=[{'type':'compaction','compact_threshold':COMPACT_THRESHOLD}]
        return path,body

    def accept(self,response):
        super().accept(response)
        self.last_compaction=None
        if self.provider!='openai':return
        # Only newly returned compaction items trigger pruning/counting.
        if not any(x.get('type')=='compaction' for x in response['native']):return
        indices=[i for i,x in enumerate(self.history) if x.get('type')=='compaction']
        if indices:
            i=indices[-1]
            if i:
                self.last_compaction={'id':self.history[i].get('id'),'removed_items':i}
                # Official stateless Responses chaining: retain the newest native
                # encrypted compaction item and every following item unchanged.
                self.history=[{'role':'developer','content':self.instructions}]+self.history[i:]
