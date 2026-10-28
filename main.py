"""Entry point: GUI that ties game.py and network.py together.

Usage:
  python main.py host [port]
  python main.py join <host_ip> [port]
"""

import queue
import sys
import tkinter.messagebox
from tkinter import *
from tkinter import ttk

import network
from game import Game

USAGE = "Usage:\n  python main.py host [port]\n  python main.py join <host_ip> [port]"

if len(sys.argv) < 2 or sys.argv[1] not in ('host', 'join'):
    print(USAGE)
    sys.exit(1)

mode = sys.argv[1]

if mode == 'host':
    port = int(sys.argv[2]) if len(sys.argv) > 2 else network.DEFAULT_PORT
    net = network.host(port)
    me = 'X'
else:
    if len(sys.argv) < 3:
        print("Usage: python main.py join <host_ip> [port]")
        sys.exit(1)
    port = int(sys.argv[3]) if len(sys.argv) > 3 else network.DEFAULT_PORT
    net = network.join(sys.argv[2], port)
    me = 'O'

game = Game()

root = Tk()
root.title(f"Tic Tac Toe - You are {me}")

buttons = [None]
for i in range(1, 10):
    bu = ttk.Button(root, text=' ')
    bu.grid(row=(i - 1) // 3, column=(i - 1) % 3, sticky='snew', ipadx=40, ipady=40)
    bu.config(command=lambda n=i: button_click(n))
    buttons.append(bu)

playerturn = ttk.Label(root, text="   Player 1 turn!  ")
playerturn.grid(row=3, column=0, sticky='snew', ipadx=40, ipady=40)

playerdetails = ttk.Label(
    root, text="    Player 1 is X\n\n    Player 2 is O\n\n    You are {}".format(me))
playerdetails.grid(row=3, column=2, sticky='snew', ipadx=40, ipady=40)

res = ttk.Button(root, text='Restart')
res.grid(row=3, column=1, sticky='snew', ipadx=40, ipady=40)
res.config(command=lambda: restart(True))


def update_turn_label():
    if not game.over:
        who = 1 if game.turn == 'X' else 2
        suffix = "(you)" if game.turn == me else ""
        playerturn['text'] = "   Player {} turn! {}  ".format(who, suffix)


def disable_buttons():
    for i in range(1, 10):
        buttons[i].state(['disabled'])


def restart(notify=False):
    game.reset()
    for i in range(1, 10):
        buttons[i]['text'] = ' '
        buttons[i].state(['!disabled'])
    update_turn_label()
    if notify:
        net.send("RESTART")


def apply_move(square, mark):
    if not game.apply_move(square, mark):
        return False
    buttons[square]['text'] = mark
    if game.over:
        disable_buttons()
        if game.winner == 'X':
            tkinter.messagebox.showinfo("Tic Tac Toe", "Winner is player 1")
        elif game.winner == 'O':
            tkinter.messagebox.showinfo("Tic Tac Toe", "Winner is player 2")
        else:
            tkinter.messagebox.showinfo("Tic Tac Toe", "Match is Draw.")
    update_turn_label()
    return True


def button_click(square):
    # only allow clicking on your own turn; apply locally, then tell the peer
    if apply_move(square, me):
        net.send("MOVE {}".format(square))


def poll():
    """Runs on the Tk thread: handle messages from the peer."""
    while True:
        try:
            msg = net.incoming.get_nowait()
        except queue.Empty:
            break
        parts = msg.split()
        if not parts:
            continue
        if parts[0] == 'MOVE' and len(parts) == 2 and parts[1].isdigit():
            opp = 'O' if me == 'X' else 'X'
            apply_move(int(parts[1]), opp)
        elif parts[0] == 'RESTART':
            restart(False)
        elif parts[0] == 'QUIT':
            disable_buttons()
            tkinter.messagebox.showinfo("Tic Tac Toe", "Opponent disconnected.")
            return
    root.after(100, poll)


def on_close():
    net.close()
    root.destroy()


update_turn_label()
root.protocol("WM_DELETE_WINDOW", on_close)
root.after(100, poll)
root.mainloop()
