"""Sockets only: host/join, send, and a background receiver.
No GUI and no game rules in this file."""

import queue
import socket
import threading

DEFAULT_PORT = 5555


class Connection:
    def __init__(self, sock):
        self.sock = sock
        self.incoming = queue.Queue()   # lines received from the peer
        threading.Thread(target=self._receiver, daemon=True).start()

    def _receiver(self):
        try:
            for line in self.sock.makefile('r'):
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
