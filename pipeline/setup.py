"""Include pinned resource trees in wheels as well as editable checkouts."""
from pathlib import Path
import shutil
from setuptools import setup
from setuptools.command.build_py import build_py

class Build(build_py):
    def run(self):
        super().run()
        root=Path(__file__).parent
        target=Path(self.build_lib)/'mechascent/bundle'
        target.mkdir(parents=True,exist_ok=True)
        for name in ('vendor','packet','designer_packet','config','design_checks'):
            shutil.copytree(root/name,target/name,dirs_exist_ok=True,
                ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.local.json'))
        for name in ('release.lock.json','runtime.lock.json','PROVENANCE.json','NOTICE.txt'):
            shutil.copyfile(root/name,target/name)

setup(cmdclass={'build_py':Build})
