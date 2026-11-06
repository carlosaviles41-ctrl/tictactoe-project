"""Sockets only: connecting, send, and a background receiver.
No GUI and no game rules in this file.

Two ways to connect:
  host() / join()              direct, same network or port forwarding (used by main.py)
  host_relay() / join_relay()  through the public relay server in server.py, with a
                               4-letter room code. Works from anywhere (used by main_pygame.py)
"""

import os
import queue
import socket
import threading

DEFAULT_PORT = 5555

# Where the relay server (server.py) is running. After you deploy it, put its address here
# and commit it, so everybody who clones the project connects to it automatically.
# For testing you can override it without editing code:
#   XOARENA_SERVER=my.server.com XOARENA_PORT=5555 python main_pygame.py
#RELAY_HOST = os.environ.get("XOARENA_SERVER", "localhost")
RELAY_HOST = os.environ.get("XOARENA_SERVER", "192.168.0.183")
RELAY_PORT = int(os.environ.get("XOARENA_PORT", DEFAULT_PORT))

CODE_LEN = 4           # letters in a room code (server.py must use the same)
CONNECT_TIMEOUT = 10   # seconds to reach the server


class Connection:
    def __init__(self, sock, reader=None):
        self.sock = sock
        self._reader = reader or sock.makefile('r')
        self.incoming = queue.Queue()   # lines received from the peer
        threading.Thread(target=self._receiver, daemon=True).start()

    def _receiver(self):
        try:
            for line in self._reader:
                self.incoming.put(line.strip())
        except OSError:
            pass
        self.incoming.put('QUIT')

    def send(self, msg):
        try:
            self.sock.sendall((msg + "\n").encode())
        except OSError:
            pass

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


# ---------- direct connection ----------

def host(port=DEFAULT_PORT):
    """Wait for one player to connect. Returns a Connection."""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(('0.0.0.0', port))
    server.listen(1)
    print(f"Waiting for Player 2 on port {port}...")
    conn, addr = server.accept()
    server.close()
    print("Player 2 connected from", addr)
    return Connection(conn)


def join(host_ip, port=DEFAULT_PORT):
    """Connect to a host. Returns a Connection."""
    conn = socket.create_connection((host_ip, port))
    print("Connected to", host_ip)
    return Connection(conn)


def get_local_ip():
    """Best guess at this computer's LAN address, to show the host so they can share it."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        s.close()


# ---------- through the relay server ----------

def host_relay(progress=None, server=None, port=None):
    """Ask the relay for a room and wait until someone joins it. Returns a Connection.

    progress("socket", sock) is called right after connecting (so the caller can close it
    to cancel) and progress("room", code) when the room code arrives.
    """
    sock = socket.create_connection((server or RELAY_HOST, port or RELAY_PORT),
                                    timeout=CONNECT_TIMEOUT)
    if progress:
        progress("socket", sock)
    reader = sock.makefile('r')
    try:
        sock.sendall(b"HOST\n")
        parts = reader.readline().split()
        if len(parts) != 2 or parts[0] != 'ROOM':
            raise OSError("the game server did not answer correctly")
        if progress:
            progress("room", parts[1])
        sock.settimeout(None)               # now wait as long as it takes for Player 2
        if reader.readline().strip() != 'PAIRED':
            raise OSError("nobody joined the room")
    except OSError:
        sock.close()
        raise
    return Connection(sock, reader)


def join_relay(code, server=None, port=None):
    """Join the room with this code. Returns a Connection."""
    sock = socket.create_connection((server or RELAY_HOST, port or RELAY_PORT),
                                    timeout=CONNECT_TIMEOUT)
    reader = sock.makefile('r')
    try:
        sock.sendall("JOIN {}\n".format(code.strip().upper()).encode())
        answer = reader.readline().strip()
        if answer != 'OK':
            if answer.startswith('ERR '):
                raise OSError(answer[4:])
            raise OSError("the game server closed the connection")
        sock.settimeout(None)
    except OSError:
        sock.close()
        raise
    return Connection(sock, reader)
