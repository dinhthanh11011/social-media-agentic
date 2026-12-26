"""Run as `python tty_exec.py prog args…`: makes stdin the controlling terminal, then becomes the program.

Without it resize (SIGWINCH) and Ctrl-C never reach the program. A `preexec_fn` cannot do this: uvloop calls it
before it has set up stdin and the new session.
"""
import fcntl
import os
import sys
import termios

fcntl.ioctl(0, termios.TIOCSCTTY, 0)
try:
    os.execvp(sys.argv[1], sys.argv[1:])
except OSError as e:
    sys.exit(f"{sys.argv[1]}: {e.strerror}")
