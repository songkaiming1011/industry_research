"""Run a Python entry point with outbound sockets disabled in this process."""
from pathlib import Path
import runpy
import socket
import sys

def deny(*args, **kwargs):
    raise OSError('Offline completion: network disabled')
socket.socket.connect = deny
socket.create_connection = deny
sys.argv = sys.argv[1:]
runpy.run_path(str(Path(sys.argv[0]).resolve()), run_name='__main__')
