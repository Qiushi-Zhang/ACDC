"""Start numerical/CAD children independently of the caller's Python runtime."""
import os
from pathlib import Path
from config import RUNTIME,LIBS

def clean_env(out,cad=False):
 # Whitelist avoids FreeCAD/AppImage Python and dynamic-loader contamination,
 # and does not propagate API credentials to an offline numerical worker.
 env={k:os.environ[k] for k in ('HOME','USER','LANG','LC_ALL','TMPDIR') if k in os.environ}
 env.update(PATH='/usr/bin:/bin',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',
  OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',
  PYTHONPATH=str(RUNTIME/'usr/lib') if cad else str(LIBS),
  XDG_CACHE_HOME=str(Path(out)/'runtime_home/cache'),XDG_CONFIG_HOME=str(Path(out)/'runtime_home/config'))
 for k in ('XDG_CACHE_HOME','XDG_CONFIG_HOME'):Path(env[k]).mkdir(parents=True,exist_ok=True)
 return env
