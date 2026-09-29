"""
Runner redirect to MPR121 Nexus Application Suite (server.py)
"""
import sys
import subprocess
import os

if __name__ == "__main__":
    server_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.py")
    cmd = [sys.executable, server_path] + sys.argv[1:]
    subprocess.run(cmd)
