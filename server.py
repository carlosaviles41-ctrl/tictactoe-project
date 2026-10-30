"""Relay server for X O Arena. Run this once on a computer that is reachable from the internet.

    python server.py            (listens on port 5555, or the PORT environment variable)
    python server.py 6000

How it works: nobody needs to open ports or share IP addresses. Both players connect OUT to
this server. The host asks for a room and gets a 4-letter code, the other player sends that
code, and from then on the server just passes each line from one player to the other. It
knows nothing about the game rules.

Protocol (one line each):
    client -> HOST                 server -> ROOM ABCD   (later: PAIRED)
    client -> JOIN ABCD            server -> OK   or   ERR <reason>
"""

import asyncio
import os
import random
import sys

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ"   # no I or O, they look like 1 and 0
CODE_LEN = 4
MAX_ROOMS = 500
HOST_WAIT = 15 * 60          # seconds a room waits for a second player
MAX_BYTES = 1_000_000        # per direction per game, so nobody can flood the relay

rooms = {}                   # code -> Room, only rooms still waiting for Player 2


class Room:
    def __init__(self, host_writer):
        self.host_writer = host_writer
        self.peer = None                 # (reader, writer) of the joiner
        self.joined = asyncio.Event()
        self.finished = asyncio.Event()


def new_code():
    while True:
        code = "".join(random.choice(ALPHABET) for _ in range(CODE_LEN))
        if code not in rooms:
            return code


async def say(writer, text):
    writer.write((text + "\n").encode())
    await writer.drain()


def close(writer):
    try:
        writer.close()
    except Exception:
        pass


async def pipe(src, dst):
    """Copy everything from one player to the other until either side hangs up."""
    sent = 0
    try:
        while True:
            data = await src.read(1024)
            if not data:
                break
            sent += len(data)
            if sent > MAX_BYTES:
                break
            dst.write(data)
            await dst.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        close(dst)


async def do_host(reader, writer):
    if len(rooms) >= MAX_ROOMS:
        await say(writer, "ERR server is full, try again later")
        return close(writer)
    code = new_code()
    room = Room(writer)
    rooms[code] = room
    await say(writer, "ROOM " + code)
    print("room", code, "opened")

    # wait for Player 2, but notice if the host gives up first
    gone = asyncio.create_task(reader.read(1))
    came = asyncio.create_task(room.joined.wait())
    await asyncio.wait({gone, came}, timeout=HOST_WAIT, return_when=asyncio.FIRST_COMPLETED)
    joined = room.joined.is_set()
    for task in (gone, came):
        task.cancel()
    if not joined:
        rooms.pop(code, None)
        if room.peer:                    # joiner slipped in just as the host left
            close(room.peer[1])
        room.finished.set()
        close(writer)
        print("room", code, "closed (nobody joined)")
        return

    peer_reader, peer_writer = room.peer
    print("room", code, "playing")
    await asyncio.gather(pipe(reader, peer_writer), pipe(peer_reader, writer))
    room.finished.set()
    print("room", code, "finished")


async def do_join(reader, writer, code):
    room = rooms.pop(code.upper(), None)     # removed at once, so a third person can't join
    if room is None:
        await say(writer, "ERR no room with that code")
        return close(writer)
    room.peer = (reader, writer)
    await say(writer, "OK")
    await say(room.host_writer, "PAIRED")
    room.joined.set()
    await room.finished.wait()               # the host's handler does the forwarding
    close(writer)


async def handle(reader, writer):
    try:
        line = await asyncio.wait_for(reader.readline(), 10)
        parts = line.decode(errors="ignore").split()
        if parts[:1] == ["HOST"] and len(parts) == 1:
            await do_host(reader, writer)
        elif parts[:1] == ["JOIN"] and len(parts) == 2:
            await do_join(reader, writer, parts[1])
        else:
            await say(writer, "ERR bad request")
            close(writer)
    except (asyncio.TimeoutError, ConnectionError, ValueError, OSError):
        close(writer)


async def main(port):
    server = await asyncio.start_server(handle, "0.0.0.0", port, limit=1024)
    print("X O Arena relay listening on port", port)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", 5555))
    try:
        asyncio.run(main(port))
    except KeyboardInterrupt:
        pass
