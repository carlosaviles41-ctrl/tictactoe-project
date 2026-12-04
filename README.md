# X O Arena

A multi faceted tic tac toe game with a list of game modes: Classic, Don't Win and Infinite. It's online, so you can play with a friend anywhere. One player hosts and gets a 4-letter room code, the other types the code and joins. Nobody has to share an IP address or open any ports.

## Game modes

| Mode | Rule |
| --- | --- |
| Classic | Three in a row wins |
| Don't Win | Three in a row loses |
| Infinite | Each player keeps 3 marks, and placing a 4th removes your oldest |

The host picks the mode, and the other player gets it automatically.

## Requirements

- Python 3
- Pygame: `pip install pygame` (on Python 3.14 or newer, use `pip install pygame-ce` instead. It works the same)

## How to play

1. Run the game (both players):

   ```
   python3 main_pygame.py     # Mac / Linux
   py main_pygame.py          # Windows
   ```

2. Player 1 clicks **HOST**. A room code like `XXSL` appears. Send it to your friend (you play X).
3. Player 2 types the code in the **ROOM CODE** box and clicks **JOIN** (you play O).
4. The host picks a game mode and you're playing.

## How it works online

Both players connect out to a small relay server (`server.py`), which pairs them by room code and passes messages between them. Because nobody connects directly, it works from different networks, behind home routers, and on school Wi-Fi.

### Running the relay server (once, by one person)

The server has to run on a computer that's reachable from the internet, such as a cheap cloud server or a hosting service that supports TCP.

```
python3 server.py        # listens on port 5555 (or the PORT environment variable)
```

Then put its address in `network.py`:

```python
RELAY_HOST = "your-server-address"
RELAY_PORT = 5555
```

Commit that change, and everyone who clones the project will connect to your server automatically.

To try it before deploying, run the server on your own computer and expose it with a tunnel (for example `ngrok tcp 5555`). Each player then starts the game with the tunnel's address:

```
XOARENA_SERVER=0.tcp.ngrok.io XOARENA_PORT=12345 python main_pygame.py
```

On Windows PowerShell: `$env:XOARENA_SERVER="0.tcp.ngrok.io"; $env:XOARENA_PORT="12345"; python main_pygame.py`

If you leave the defaults, the game looks for the server on `localhost`, which works for two windows on the same computer.

### Playing from different networks with Tailscale

To play from two different homes without a cloud server, use Tailscale:

1. Everyone installs [Tailscale](https://tailscale.com/download) and joins the same tailnet (the host shares their computer or invites the other player).
2. The host runs the relay on their own computer and leaves it running (the computer must stay on and awake):

   ```
   python3 server.py
   ```

3. The host finds their Tailscale address (it starts with `100.`) with `tailscale ip -4`.
4. Every player starts the game pointing at that address:

   ```
   XOARENA_SERVER=100.x.y.z python3 main_pygame.py                 # Mac / Linux
   $env:XOARENA_SERVER="100.x.y.z"; py main_pygame.py              # Windows PowerShell
   ```

5. One player clicks **HOST**, the other types the room code and clicks **JOIN**.

## Project structure

| File | What it does |
| --- | --- |
| `game.py` | Game rules: board, turns, game modes, move validation, win and draw checks |
| `network.py` | Sockets: connecting through the relay (or directly), send and receive messages |
| `server.py` | The relay server that pairs players by room code |
| `main_pygame.py` | The game window (pygame) that connects the rules and the network |
| `background_fx.py` | The animated coliseum background (stars, torches, fireflies, clouds, a bird) |
| `assets/` | Hand-drawn pixel art (`background.png`, `gladiator.png`, `swords.png` for the X, `o.png` for the O, `btn_host.png`, `join.png`) and the game font |

## Messages between players

Plain text, one per line: `MODE <classic|dontwin|infinite>`, `MOVE <1-9>`, `RESTART`, and `QUIT` (added automatically when the other player disconnects). The relay server only passes these along. The game rules run on each player's computer.

## Team

Built for Datacomm at UPR Bayamón by Carlos Aviles Figueroa and Pamela Ramos Rosario.

## Credits

Game font: [Press Start 2P](https://fonts.google.com/specimen/Press+Start+2P) by CodeMan38, used under the SIL Open Font License.
