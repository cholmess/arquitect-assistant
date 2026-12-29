"""Checked same-run frontend build handoff for unprivileged CI browser jobs.
Packs only regular files from frontend/build, binds exact checkout and lock SHA,
and restores only after archive and member hash checks. No tar extractall or
cross-run download. This is integrity/provenance within one untrusted PR run,
not a signed production build artifact.
"""
import argparse
import hashlib
import json
from pathlib import Path,PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
MIB=1024*1024
MAX_FILE=64*MIB
MAX_TOTAL=128*1024*1024
MAX_MANIFEST=1024*1024
MAX_FILES=2048
SHA=re.compile(r'[0-9a-f]{40}\Z')
DIGEST=re.compile(r'[0-9a-f]{64}\Z')


class ArtifactError(ValueError):pass


def require(value,message):
    if not value:raise ArtifactError(message)


def digest_file(path):
    require(path.is_file() and not path.is_symlink(),'Hash input is not a regular file.')
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def source(root,expected):
    require(isinstance(expected,str) and SHA.fullmatch(expected),'Expected exact checkout SHA required.')
    actual=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
    require(actual==expected,'CI checkout SHA differs from expected event commit.')
    return {'commit':actual,'package_lock_sha256':digest_file(root/'frontend/package-lock.json')}


def relative(name):
    require(isinstance(name,str) and 0<len(name)<=512 and not name.startswith('/') and '\\' not in name and ':' not in name and not any(ord(c)<32 or ord(c)==127 for c in name),'Unsafe artifact path.')
    parts=name.split('/')
    require(all(v and not v.startswith('.') for v in parts) and PurePosixPath(name).as_posix()==name,'Unsafe artifact path.')
    return name


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def unique(pairs):
    result={}
    for k,v in pairs:
        require(k not in result,'Duplicate artifact manifest key.');result[k]=v
    return result


def zip_member(z,name,data):
    info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.create_system=3;info.external_attr=(stat.S_IFREG|0o644)<<16;info.compress_type=zipfile.ZIP_DEFLATED
    z.writestr(info,data)


def pack(root,archive,expected):
    ident=source(root,expected);build=root/'frontend/build'
    require(build.is_dir() and not build.is_symlink(),'Missing regular frontend build directory.')
    records=[];total=0
    for path in sorted(build.rglob('*')):
        require(not path.is_symlink(),'Symlinks are not allowed in CI build output.')
        if path.is_dir():continue
        require(path.is_file(),'Non-regular file in CI build output.')
        rel=relative(path.relative_to(build).as_posix());size=path.stat().st_size;total+=size
        require(size<=MAX_FILE and total<=MAX_TOTAL and len(records)<MAX_FILES,'Built frontend exceeds artifact budget.')
        records.append({'path':rel,'bytes':size,'sha256':digest_file(path)})
    require(any(x['path']=='index.html' for x in records) and any(x['path'].startswith('static/js/') and x['path'].endswith('.js') for x in records),'Frontend build is incomplete.')
    manifest=canonical({'schema':'ci-frontend-build/v1','source':ident,'files':records})
    require(len(manifest)<=MAX_MANIFEST,'Frontend manifest too large.')
    require(not archive.exists() and not archive.is_symlink(),'Refusing to overwrite CI artifact.')
    with zipfile.ZipFile(archive,'x') as z:
        zip_member(z,'manifest.json',manifest)
        for row in records:
            path=build/row['path'];require(path.is_file() and not path.is_symlink(),'Build changed during artifact packing.');data=path.read_bytes()
            require(len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256'],'Build changed during artifact packing.')
            zip_member(z,'build/'+row['path'],data)
    require(archive.stat().st_size<=MAX_TOTAL+MAX_MANIFEST+4*MIB,'Compressed CI artifact exceeds budget.')
    return digest_file(archive)


def restore(root,archive,expected,expected_digest):
    ident=source(root,expected)
    require(isinstance(expected_digest,str) and DIGEST.fullmatch(expected_digest),'Expected archive SHA-256 required.')
    require(archive.is_file() and not archive.is_symlink() and archive.stat().st_size<=MAX_TOTAL+MAX_MANIFEST+4*MIB,'Invalid CI frontend archive.')
    require(digest_file(archive)==expected_digest,'CI frontend archive SHA-256 mismatch.')
    destination=root/'frontend/build'
    require(not destination.exists() and not destination.is_symlink(),'Refusing to overwrite an existing frontend build.')
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist();names=[i.filename for i in infos]
        require(1<len(infos)<=MAX_FILES+1 and len(names)==len(set(names)) and 'manifest.json' in names,'Invalid/duplicate CI artifact members.')
        require(all(stat.S_ISREG(i.external_attr>>16) and not i.is_dir() and not i.flag_bits&1 for i in infos),'Unexpected archive member type.')
        item=z.getinfo('manifest.json');require(item.file_size<=MAX_MANIFEST,'CI artifact manifest too large.')
        raw=z.read(item);manifest=json.loads(raw.decode('utf-8'),object_pairs_hook=unique)
        require(isinstance(manifest,dict) and set(manifest)=={'schema','source','files'} and manifest['schema']=='ci-frontend-build/v1' and manifest['source']==ident,'Artifact source/version mismatch.')
        rows=manifest['files'];require(isinstance(rows,list) and 1<=len(rows)<=MAX_FILES,'Invalid artifact file inventory.')
        expected_names={'manifest.json'};total=0
        for row in rows:
            require(isinstance(row,dict) and set(row)=={'path','bytes','sha256'},'Invalid artifact file record.')
            name='build/'+relative(row['path']);size=row['bytes']
            require(name not in expected_names and type(size) is int and 0<=size<=MAX_FILE and isinstance(row['sha256'],str) and DIGEST.fullmatch(row['sha256']),'Invalid/duplicate artifact file record.')
            expected_names.add(name);total+=size
            require(total<=MAX_TOTAL,'Artifact uncompressed budget exceeded.')
            require(name in names and z.getinfo(name).file_size==size,'Artifact file length mismatch.')
        require(set(names)==expected_names and 'build/index.html' in expected_names and any(n.startswith('build/static/js/') and n.endswith('.js') for n in expected_names),'Artifact member inventory mismatch.')
        # Never use extractall. Verify each path/actual byte hash, stage in a
        # fresh private directory, then atomically expose the verified build.
        with tempfile.TemporaryDirectory(prefix='.verified-ci-build-',dir=destination.parent) as td:
            staging=Path(td)/'build';staging.mkdir()
            for row in rows:
                with z.open('build/'+row['path']) as f:data=f.read(row['bytes']+1)
                require(len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256'],'Artifact member SHA-256 mismatch.')
                target=staging/row['path'];target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
            require(not destination.exists() and not destination.is_symlink(),'Destination appeared during artifact verification.')
            staging.rename(destination)
    return len(rows)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('operation',choices=('pack','restore'));parser.add_argument('--archive',type=Path,required=True);parser.add_argument('--expected-commit',required=True);parser.add_argument('--expected-digest')
    args=parser.parse_args()
    try:
        if args.operation=='pack':print(pack(ROOT,args.archive,args.expected_commit))
        else:print(f'Verified exact-head frontend artifact: {restore(ROOT,args.archive,args.expected_commit,args.expected_digest)} files')
    except (ArtifactError,zipfile.BadZipFile,UnicodeError,json.JSONDecodeError,OSError,subprocess.CalledProcessError) as exc:
        print(f'CI frontend artifact rejected: {exc}',file=sys.stderr);sys.exit(1)
