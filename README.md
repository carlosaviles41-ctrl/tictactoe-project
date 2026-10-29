# Tic Tac Toe with Sockets in Python

A tic tac toe game that when you place the fourth item, the first one placed goes away. This game is multiplayer so it's perfect when you wanna play with buddies. 

## Requirements

- Python 3 (tkinter comes with the standard installer)
- Both players on the same network, or the host's port forwarded

## How to play

Player 1 hosts the game (and plays X):

```
python main.py host
```

Player 2 joins with the host's IP address (and plays O):

```
python main.py join <host_ip>
```

The default port is 5555. To use another one, add it at the end:

```
python main.py host 6000
python main.py join <host_ip> 6000
```

When you try to connect, start the host first and wait for the "Player 2 connected" message before the other player joins. If the connection fails, check the IP address, make sure both of you use the same port, and check that your firewall allows Python.

## Project structure

| File | What it does |
| --- | --- |
| `game.py` | Game rules: board, turns, move validation, win and draw checks |
| `network.py` | Sockets: host, join, send and receive messages |
| `main.py` | tkinter window that connects the game and the network |

## Messages between players

Plain text, one per line: `MOVE <1-9>`, `RESTART`, and `QUIT` (sent automatically when the other player disconnects).

## Team

Built for Datacomm at UPR Bayamón by Carlos Aviles Figueroa and Pamela Ramos Rosario.
