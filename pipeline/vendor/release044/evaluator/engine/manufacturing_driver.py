"""Run the pinned mesh/slicer stack in its own compatible Python runtime."""
import sys,json
from pathlib import Path
import bootstrap
bootstrap.activate()
from manufacturing import evaluate
if __name__=='__main__':
    evaluate(Path(sys.argv[1]).resolve(),json.loads(Path(sys.argv[2]).read_text()))
