"""Build one Windows x64 bundled ZIP from a clean gated source export and pinned assets.
Usage: python installer/build-distribution.py CLEAN_SOURCE_EXPORT ASSET_DIRECTORY NEW_ZIP
The node executable on the build host is used for verification, not Windows execution.
"""
import hashlib, json, pathlib, shutil, subprocess, sys, tempfile, zipfile

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):
            h.update(b)
    return h.hexdigest()

def build(source,assets,output):
    source,assets,output=(pathlib.Path(x).resolve() for x in (source,assets,output))
    if output.exists() or not source.is_dir() or not assets.is_dir():
        raise ValueError('Need existing clean source and assets, and a new ZIP path')
    for rel in ('.git','.ayat-state','.ayat-virtual','node_modules','docs/repeat'):
        if (source/rel).exists():raise ValueError('Export clean source first: '+rel)
    for p in source.rglob('*'):
        if p.is_symlink():raise ValueError('Source symlinks forbidden')
    with tempfile.TemporaryDirectory(prefix='ayat-complete-distribution-') as d:
        stage=pathlib.Path(d)
        shutil.copytree(source,stage/'app')
        for name in ('Install-AYAT.cmd','Start-AYAT.cmd','Start-AYAT-Text.cmd','Start-AYAT-Router.cmd','Check-AYAT.cmd','Open-AYAT-Preview.cmd','README-FIRST.txt'):
            shutil.copyfile(stage/'app'/'installer'/name,stage/name)
        subprocess.run([sys.executable,str(stage/'app'/'installer'/'build-runtime.py'),str(assets),str(stage/'runtime')],check=True)
        router=stage/'router';router.mkdir()
        for f in json.loads((stage/'app'/'installer'/'router-pins.json').read_text())['files']:
            p=assets/f['path']
            if p.is_symlink() or p.stat().st_size!=f['bytes'] or sha(p)!=f['sha256']:
                raise ValueError('Router source asset checksum failed: '+str(p))
            shutil.copyfile(p,router/f['path'])
        subprocess.run(['node',str(stage/'app'/'installer'/'portable.mjs'),'verify-package'],check=True)
        with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED,compresslevel=4,allowZip64=True) as z:
            for p in sorted(stage.rglob('*')):
                if p.is_file():z.write(p,p.relative_to(stage).as_posix())
        with zipfile.ZipFile(output) as z:
            if z.testzip() is not None:raise ValueError('Written ZIP failed CRC verification')
        print('Verified ZIP:',output.name,output.stat().st_size,'bytes SHA256',sha(output))

if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit(__doc__)
    build(*sys.argv[1:])
