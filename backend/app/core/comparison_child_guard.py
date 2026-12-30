"""Private trusted exec trampoline for the dedicated comparison process group."""
import ctypes
import os
import signal
import sys


def main():
    if sys.platform!="linux" or len(sys.argv)<4:return 70
    try:
        parent=int(sys.argv[1]);command=sys.argv[2:]
        if (parent<=1 or os.getppid()!=parent or os.getpgrp()!=parent or os.getsid(0)!=parent
                or os.path.realpath(command[0])!=os.path.realpath(sys.executable)):
            return 70
        if ctypes.CDLL(None,use_errno=True).prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=parent:return 70
        # The death signal survives ordinary exec; the trusted worker remains
        # in this group, with inherited resource limits and minimal env.
        os.execv(command[0],command)
    except (ValueError,OSError):return 70


if __name__=="__main__":sys.exit(main())
