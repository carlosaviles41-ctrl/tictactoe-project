import socket
import sys
import threading
import queue
from tkinter import *
from tkinter import ttk
import tkinter.messagebox

# ---------------------------------------------------------------
# Usage:
#   Host (Player 1, X):   python tictactoe_net.py host [port]
#   Join (Player 2, O):   python tictactoe_net.py join <host_ip> [port]
# ---------------------------------------------------------------
DEFAULT_PORT = 5555

if len(sys.argv) < 2 or sys.argv[1] not in ('host', 'join'):
    print("Usage:\n  python tictactoe.py host [port]\n  python tictactoe.py join <host_ip> [port]")
    sys.exit(1)

mode = sys.argv[1]

if mode == 'host':
    port = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_PORT
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(('0.0.0.0', port))
    server.listen(1)
    print("Waiting for Player 2 on port {}...".format(port))
    conn, addr = server.accept()
    print("Player 2 connected from", addr)
    me = 'X'
else:
    if len(sys.argv) < 3:
        print("Usage: python tictactoe.py join <host_ip> [port]")
        sys.exit(1)
    host_ip = sys.argv[2]
    port = int(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_PORT
    conn = socket.create_connection((host_ip, port))
    print("Connected to", host_ip)
    me = 'O'

incoming = queue.Queue()


def receiver():
    """Background thread: read newline-delimited messages from the peer."""
    try:
        for line in conn.makefile('r'):
            incoming.put(line.strip())
    except OSError:
        pass
    incoming.put('QUIT')


def send(msg):
    try:
        conn.sendall((msg + "\n").encode())
    except OSError:
        pass


threading.Thread(target=receiver, daemon=True).start()

root = Tk()
root.title("Tic Tac Toe - You are {}".format(me))
#add Buttons
bu1=ttk.Button(root,text=' ')
bu1.grid(row=0,column=0,sticky='snew',ipadx=40,ipady=40)
bu1.config(command=lambda: ButtonClick(1))

bu2=ttk.Button(root,text=' ')
bu2.grid(row=0,column=1,sticky='snew',ipadx=40,ipady=40)
bu2.config(command=lambda: ButtonClick(2))

bu3=ttk.Button(root,text=' ')
bu3.grid(row=0,column=2,sticky='snew',ipadx=40,ipady=40)
bu3.config(command=lambda: ButtonClick(3))

bu4=ttk.Button(root,text=' ')
bu4.grid(row=1,column=0,sticky='snew',ipadx=40,ipady=40)
bu4.config(command=lambda: ButtonClick(4))

bu5=ttk.Button(root,text=' ')
bu5.grid(row=1,column=1,sticky='snew',ipadx=40,ipady=40)
bu5.config(command=lambda: ButtonClick(5))

bu6=ttk.Button(root,text=' ')
bu6.grid(row=1,column=2,sticky='snew',ipadx=40,ipady=40)
bu6.config(command=lambda: ButtonClick(6))

bu7=ttk.Button(root,text=' ')
bu7.grid(row=2,column=0,sticky='snew',ipadx=40,ipady=40)
bu7.config(command=lambda: ButtonClick(7))

bu8=ttk.Button(root,text=' ')
bu8.grid(row=2,column=1,sticky='snew',ipadx=40,ipady=40)
bu8.config(command=lambda: ButtonClick(8))

bu9=ttk.Button(root,text=' ')
bu9.grid(row=2,column=2,sticky='snew',ipadx=40,ipady=40)
bu9.config(command=lambda: ButtonClick(9))

buttons = [None, bu1, bu2, bu3, bu4, bu5, bu6, bu7, bu8, bu9]

playerturn=ttk.Label(root,text="   Player 1 turn!  ")
playerturn.grid(row=3,column=0,sticky='snew',ipadx=40,ipady=40)

playerdetails=ttk.Label(root,text="    Player 1 is X\n\n    Player 2 is O\n\n    You are {}".format(me))
playerdetails.grid(row=3,column=2,sticky='snew',ipadx=40,ipady=40)

res=ttk.Button(root,text='Restart')
res.grid(row=3,column=1,sticky='snew',ipadx=40,ipady=40)
res.config(command=lambda: restartbutton(True))

a=1
b=0
c=0

def update_turn_label():
    if c == 0:
        mark = 'X' if a == 1 else 'O'
        who = 1 if a == 1 else 2
        suffix = "(you)" if mark == me else ""
        playerturn['text'] = "   Player {} turn! {}  ".format(who, suffix)

def restartbutton(notify=False):
    global a,b,c
    a=1
    b=0
    c=0
    for i in range(1, 10):
        buttons[i]['text'] = ' '
        buttons[i].state(['!disabled'])
    update_turn_label()
    if notify:
        send("RESTART")

#after getting result(win or loss or draw) disable button
def disableButton():
    for i in range(1, 10):
        buttons[i].state(['disabled'])

WINS = [(1,2,3),(4,5,6),(7,8,9),(1,4,7),(2,5,8),(3,6,9),(1,5,9),(3,5,7)]

def check_result():
    global c
    for mark, name in (('X', "Winner is player 1"), ('O', "Winner is player 2")):
        for x, y, z in WINS:
            if buttons[x]['text'] == buttons[y]['text'] == buttons[z]['text'] == mark:
                disableButton()
                c = 1
                tkinter.messagebox.showinfo("Tic Tac Toe", name)
                return
    if b == 9:
        disableButton()
        c = 1
        tkinter.messagebox.showinfo("Tic Tac Toe", "Match is Draw.")

def apply_move(id, mark):
    """Place a mark if it's legal. Returns True if the move was applied."""
    global a,b
    turn_mark = 'X' if a == 1 else 'O'
    if c == 1 or mark != turn_mark or buttons[id]['text'] != ' ':
        return False
    buttons[id]['text'] = mark
    a = 0 if a == 1 else 1
    b += 1
    check_result()
    update_turn_label()
    return True

def ButtonClick(id):
    print("ID:{}".format(id))
    #only allow clicking on your own turn; apply locally, then tell the peer
    if apply_move(id, me):
        send("MOVE {}".format(id))

def poll():
    """Runs on the Tk thread: handle messages from the peer."""
    while True:
        try:
            msg = incoming.get_nowait()
        except queue.Empty:
            break
        parts = msg.split()
        if not parts:
            continue
        if parts[0] == 'MOVE' and len(parts) == 2 and parts[1].isdigit():
            opp = 'O' if me == 'X' else 'X'
            apply_move(int(parts[1]), opp)
        elif parts[0] == 'RESTART':
            restartbutton(False)
        elif parts[0] == 'QUIT':
            disableButton()
            tkinter.messagebox.showinfo("Tic Tac Toe", "Opponent disconnected.")
            return
    root.after(100, poll)

def on_close():
    try:
        conn.close()
    except OSError:
        pass
    root.destroy()

update_turn_label()
root.protocol("WM_DELETE_WINDOW", on_close)
root.after(100, poll)
root.mainloop()