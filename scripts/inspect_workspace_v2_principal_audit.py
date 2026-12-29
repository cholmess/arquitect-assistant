"""Explicit local operator extraction of technical token-principal audit only."""
import argparse,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',required=True,type=Path);p.add_argument('--workspace',required=True)
    p.add_argument('--output',required=True,type=Path)
    a=p.parse_args()
    sys.path.insert(0,str(ROOT/'backend'))
    from app.core.server_workspace_v2_principal import PrincipalSnapshotStore
    from app.core.server_workspace import WorkspaceConfigError,WorkspaceStorageError,WorkspaceInputError,canonical_json,_private_parent
    try:
        # Never initialize an absent database from an audit request. Files are
        # operator-owned; store also checks exact schema/path/private sidecars.
        if not a.db.is_absolute() or not a.output.is_absolute() or not a.db.is_file() or a.db.is_symlink() or os.path.lexists(a.output):
            raise ValueError('Existing private principal DB and new output required.')
        store=PrincipalSnapshotStore(a.db,read_only=True)
        events=store.audit_events(a.workspace)
        payload={'schema':'workspace-token-principal-audit-export/v1','workspace_id':a.workspace,'events':events,
                 'human_actor_authenticated':False,'tamper_proof_against_operator':False}
        _private_parent(a.output)
        fd=os.open(a.output,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        with os.fdopen(fd,'wb') as f:
            f.write(canonical_json(payload));f.flush();os.fsync(f.fileno())
    except (ValueError,OSError,WorkspaceConfigError,WorkspaceStorageError,WorkspaceInputError):
        p.exit(1,'Audit extraction refused; check private storage and scope.\n')
    print('Local technical-token audit metadata only; declared human actors are not authenticated.')
    return 0

if __name__=='__main__':sys.exit(main())
