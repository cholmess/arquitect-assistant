"""Local pilot runtime. Refuses secret-bearing or unsafe slot overrides."""
import os
import sys

LOCAL_DB = "sqlite:////tmp/arquitect-pilot.sqlite"


def validate_config(env,detected_slots):
    document=env.get('ARCHITECT_MAX_DOCUMENT_REQUESTS','1')
    kernels=env.get('ARCHITECT_IFC_MAX_KERNELS','1')
    if document not in ('1','2') or kernels not in ('1','2'):
        raise ValueError('Pilot slots must be explicitly 1 or 2.')
    if int(document)>int(kernels):
        raise ValueError('Document slots cannot exceed the IFC kernel budget in this pilot.')
    if (document=='2' or kernels=='2') and detected_slots<2:
        raise ValueError('Two pilot slots require visible >=8 GiB memory and >=2 CPU. Use 1/1 or increase the provisioned budget.')
    if env.get('ARCHITECT_WORKSPACE_SERVER_ENABLED')!='false' or env.get('ARCHITECT_WORKSPACE_CREDENTIALS_FILE') or env.get('ARCHITECT_WORKSPACE_DB_PATH'):
        raise ValueError('Optional server workspace storage must remain disabled and unconfigured in this pilot.')
    if (env.get('ARCHITECT_WORKSPACE_V2_SERVER_ENABLED','false')!='false' or env.get('ARCHITECT_WORKSPACE_V2_CREDENTIALS_FILE')
            or env.get('ARCHITECT_WORKSPACE_V2_DB_PATH') or env.get('ARCHITECT_WORKSPACE_V2_PRINCIPAL_MODE','false')!='false'):
        raise ValueError('Optional V2 server workspace storage must remain disabled and unconfigured in this pilot.')
    if (env.get('ARCHITECT_LARGE_IFC_DEDICATED_HOST') or env.get('ARCHITECT_LARGE_IFC_TOKEN_SHA256')
            or any(env.get(key,'false')!='false' for key in ('ARCHITECT_LARGE_IFC_ASYNC_JOBS','ARCHITECT_LARGE_IFC_SPECIALTY_DRAFT'))):
        raise ValueError('Dedicated large IFC configuration is not permitted in the local pilot.')
    if env.get('DATABASE_URL',LOCAL_DB)!=LOCAL_DB or env.get('DEBUG','false')!='false':
        raise ValueError('Pilot requires ephemeral local SQLite and debug disabled.')
    return int(document),int(kernels)


def command():
    return [sys.executable,'-m','uvicorn','main:app','--host','0.0.0.0','--port','8000',
            '--workers','1','--no-access-log','--no-proxy-headers','--no-server-header',
            '--limit-concurrency','8','--timeout-keep-alive','5','--timeout-graceful-shutdown','15']


def main():
    from app.core.ifc_runtime import _detected_default
    try:
        document,kernels=validate_config(os.environ,_detected_default())
    except ValueError as exc:
        print(str(exc),file=sys.stderr);return 2
    # Ensure validated defaults are actually passed to the application instead
    # of allowing its hardware auto-detection to unexpectedly choose two.
    os.environ['ARCHITECT_MAX_DOCUMENT_REQUESTS']=str(document)
    os.environ['ARCHITECT_IFC_MAX_KERNELS']=str(kernels)
    os.environ['DATABASE_URL']=LOCAL_DB
    os.environ['DEBUG']='false'
    if sys.argv[1:]==['--check']:
        print(f'Local pilot config valid: document={document}, IFC={kernels}, workspace disabled.');return 0
    if len(sys.argv)!=1:
        print('Unknown pilot startup option.',file=sys.stderr);return 2
    os.execv(sys.executable,command())


if __name__=='__main__':sys.exit(main())
