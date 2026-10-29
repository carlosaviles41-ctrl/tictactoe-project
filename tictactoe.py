"""Tic Tac Toe over sockets, all in one window. Just run:  python main.py

Screens: start (host or join) -> mode picker (host) / waiting (joiner) -> board.
"""

import queue
import threading
import tkinter.messagebox
from tkinter import *
from tkinter import ttk

import network
from game import Game, MODES

root = Tk()
root.title("Tic Tac Toe")

net = None           # network.Connection once connected
me = None            # 'X' for the host, 'O' for the joiner
game = None          # created once a mode is chosen
buttons = [None]
playerturn = None
frame = None         # whatever screen is currently showing
connect_result = queue.Queue()


def show_screen():
    """Replace the current screen with a fresh frame and return it."""
    global frame
    if frame is not None:
        frame.destroy()
    frame = ttk.Frame(root, padding=30)
    frame.grid()
    return frame


# ---------- start screen ----------

def start_screen():
    f = show_screen()
    ttk.Label(f, text="Tic Tac Toe", font=("Montserrat", 24, "bold")).grid(
        row=0, column=0, columnspan=2, pady=(0, 20))

    ttk.Label(f, text="Port").grid(row=1, column=0, sticky='e', padx=5)
    port_var = StringVar(value=str(network.DEFAULT_PORT))
    ttk.Entry(f, textvariable=port_var, width=8).grid(row=1, column=1, sticky='w')

    ttk.Button(f, text="Host a game",
               command=lambda: begin_host(port_var.get())).grid(
        row=2, column=0, columnspan=2, sticky='ew', ipady=10, pady=(20, 10))

    ttk.Separator(f).grid(row=3, column=0, columnspan=2, sticky='ew', pady=10)

    ttk.Label(f, text="Host's IP").grid(row=4, column=0, sticky='e', padx=5)
    ip_var = StringVar()
    ttk.Entry(f, textvariable=ip_var, width=18).grid(row=4, column=1, sticky='w')

    ttk.Button(f, text="Join a game",
               command=lambda: begin_join(ip_var.get().strip(), port_var.get())).grid(
        row=5, column=0, columnspan=2, sticky='ew', ipady=10, pady=(10, 0))


def parse_port(text):
    try:
        port = int(text)
        if 1 <= port <= 65535:
            return port
    except ValueError:
        pass
    tkinter.messagebox.showerror("Tic Tac Toe", "Port must be a number from 1 to 65535.")
    return None


# ---------- connecting (runs in a thread so the window never freezes) ----------

def connect_async(fn, *args):
    def work():
        try:
            connect_result.put(('ok', fn(*args)))
        except OSError as e:
            connect_result.put(('err', e))
    threading.Thread(target=work, daemon=True).start()
    root.after(100, check_connect)


def check_connect():
    global net
    try:
        status, value = connect_result.get_nowait()
    except queue.Empty:
        root.after(100, check_connect)
        return
    if status == 'err':
        tkinter.messagebox.showerror("Tic Tac Toe", "Could not connect:\n{}".format(value))
        start_screen()
        return
    net = value
    root.protocol("WM_DELETE_WINDOW", on_close)
    if me == 'X':
        mode_screen()
    else:
        waiting_screen("Waiting for the host to pick a game mode...")
    root.after(100, poll)


def begin_host(port_text):
    global me
    port = parse_port(port_text)
    if port is None:
        return
    me = 'X'
    f = show_screen()
    ttk.Label(f, text="Waiting for Player 2...", font=("Helvetica", 16)).grid(pady=10)
    ttk.Label(f, text="Tell them to join with:\nIP  {}\nPort  {}".format(
        network.get_local_ip(), port), justify=CENTER).grid(pady=10)
    connect_async(network.host, port)


def begin_join(ip, port_text):
    global me
    port = parse_port(port_text)
    if port is None:
        return
    if not ip:
        tkinter.messagebox.showerror("Tic Tac Toe", "Enter the host's IP address.")
        return
    me = 'O'
    f = show_screen()
    ttk.Label(f, text="Connecting to {}...".format(ip), font=("Helvetica", 16)).grid(pady=10)
    connect_async(network.join, ip, port)


def waiting_screen(text):
    f = show_screen()
    ttk.Label(f, text=text, font=("Helvetica", 14)).grid(pady=20)


# ---------- mode picker (host only) ----------

def mode_screen():
    f = show_screen()
    ttk.Label(f, text="Pick a game mode", font=("Helvetica", 18, "bold")).grid(pady=(0, 15))
    for key, name in MODES.items():
        ttk.Button(f, text=name, command=lambda k=key: choose_mode(k)).grid(
            sticky='ew', ipadx=40, ipady=10, pady=4)


def choose_mode(key):
    """Host clicked a mode button: tell the joiner, then start."""
    net.send("MODE {}".format(key))
    start_game(key)


# ---------- board ----------

def start_game(key):
    global game, playerturn, buttons
    if game is not None:
        return
    game = Game(key)
    buttons = [None]
    f = show_screen()
    f.config(padding=0)
    root.title("Tic Tac Toe ({}) - You are {}".format(MODES[key], me))

    for i in range(1, 10):
        bu = ttk.Button(f, text=' ')
        bu.grid(row=(i - 1) // 3, column=(i - 1) % 3, sticky='snew', ipadx=40, ipady=40)
        bu.config(command=lambda n=i: button_click(n))
        buttons.append(bu)

    playerturn = ttk.Label(f, text="   Player 1 turn!  ")
    playerturn.grid(row=3, column=0, sticky='snew', ipadx=40, ipady=40)

    details = ttk.Label(
        f, text="    Mode: {}\n\n    Player 1 is X\n\n    Player 2 is O\n\n    You are {}".format(
            MODES[key], me))
    details.grid(row=3, column=2, sticky='snew', ipadx=40, ipady=40)

    res = ttk.Button(f, text='Restart')
    res.grid(row=3, column=1, sticky='snew', ipadx=40, ipady=40)
    res.config(command=lambda: restart(True))

    update_turn_label()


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
    if game.removed:                       # Infinite: oldest mark disappears
        buttons[game.removed]['text'] = ' '
    if game.over:
        disable_buttons()
        if game.winner is None:
            tkinter.messagebox.showinfo("Tic Tac Toe", "Match is Draw.")
        else:
            player = 1 if game.winner == 'X' else 2
            tkinter.messagebox.showinfo("Tic Tac Toe", "Winner is player {}".format(player))
    update_turn_label()
    return True


def button_click(square):
    # only allow clicking on your own turn; apply locally, then tell the peer
    if apply_move(square, me):
        net.send("MOVE {}".format(square))


# ---------- network messages ----------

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
        if parts[0] == 'MODE' and len(parts) == 2 and parts[1] in MODES:
            start_game(parts[1])
        elif game is None:
            if parts[0] == 'QUIT':
                tkinter.messagebox.showinfo("Tic Tac Toe", "Opponent disconnected.")
                return
        elif parts[0] == 'MOVE' and len(parts) == 2 and parts[1].isdigit():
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
    if net:
        net.close()
    root.destroy()


start_screen()
root.mainloop()
