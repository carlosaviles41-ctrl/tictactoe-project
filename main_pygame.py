"""Tic Tac Toe over sockets, pygame version. Just run:  python main_pygame.py

Screens: start (host or join) -> mode picker (host) / waiting (joiner) -> board.
Uses game.py for the rules and network.py for the sockets, same as main.py.

Optional art from Figma: drop PNGs in an assets/ folder next to this file
  assets/background.png   full-window background (600x720)
  assets/logo.png         replaces the "Tic Tac Toe" title text
Everything still works (and animates) without them.
"""

import math
import os
import queue
import random
import threading
import time

import pygame

import network
from game import Game, MODES, WINS

W, H = 600, 720
FPS = 60

# colors
BG = (24, 26, 38)
PANEL = (38, 41, 60)
PANEL_HOVER = (52, 56, 82)
TEXT = (235, 237, 245)
MUTED = (140, 146, 170)
X_COLOR = (255, 107, 129)
O_COLOR = (86, 204, 242)
GOOD = (120, 224, 143)
BAD = (255, 107, 107)

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

MODE_HINTS = {
    'classic': "Three in a row wins",
    'dontwin': "Three in a row loses",
    'infinite': "3 marks each, your oldest vanishes",
}

BOARD = pygame.Rect(60, 140, 480, 480)
CELL = BOARD.width // 3


# ---------- small helpers ----------

def lerp(a, b, t):
    return a + (b - a) * t


def ease_out_cubic(t):
    return 1 - (1 - t) ** 3


def ease_out_back(t):
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def draw_mark(surface, mark, center, size, alpha=255, scale=1.0):
    """Draw an X or an O with lines (no font), so it can pop and fade."""
    s = int(size * scale)
    if s < 4:
        return
    tmp = pygame.Surface((s + 40, s + 40), pygame.SRCALPHA)
    c = (tmp.get_width() // 2, tmp.get_height() // 2)
    r = s // 2
    thick = max(4, s // 9)
    if mark == 'X':
        pygame.draw.line(tmp, X_COLOR, (c[0] - r, c[1] - r), (c[0] + r, c[1] + r), thick)
        pygame.draw.line(tmp, X_COLOR, (c[0] - r, c[1] + r), (c[0] + r, c[1] - r), thick)
    else:
        pygame.draw.circle(tmp, O_COLOR, c, r, thick)
    tmp.set_alpha(max(0, min(255, int(alpha))))
    surface.blit(tmp, tmp.get_rect(center=center))


class Button:
    def __init__(self, rect, label, sub=None):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.sub = sub
        self.hover = 0.0          # 0..1, eased toward the target each frame

    def update(self, mouse):
        target = 1.0 if self.rect.collidepoint(mouse) else 0.0
        self.hover = lerp(self.hover, target, 0.25)

    def clicked(self, event):
        return (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                and self.rect.collidepoint(event.pos))

    def draw(self, surface, fonts):
        grow = int(6 * self.hover)
        r = self.rect.inflate(grow * 2, grow)
        color = tuple(int(lerp(PANEL[i], PANEL_HOVER[i], self.hover)) for i in range(3))
        pygame.draw.rect(surface, color, r, border_radius=14)
        pygame.draw.rect(surface, (X_COLOR if self.hover > 0.5 else (70, 75, 105)),
                         r, width=2, border_radius=14)
        if self.sub:
            t = fonts['btn'].render(self.label, True, TEXT)
            surface.blit(t, t.get_rect(center=(r.centerx, r.centery - 10)))
            s = fonts['small'].render(self.sub, True, MUTED)
            surface.blit(s, s.get_rect(center=(r.centerx, r.centery + 16)))
        else:
            t = fonts['btn'].render(self.label, True, TEXT)
            surface.blit(t, t.get_rect(center=r.center))


class TextInput:
    def __init__(self, rect, text="", placeholder="", allowed=None, max_len=20):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.placeholder = placeholder
        self.allowed = allowed
        self.max_len = max_len
        self.active = False

    def handle(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.active = self.rect.collidepoint(event.pos)
        elif self.active and event.type == pygame.TEXTINPUT:
            for ch in event.text:
                if (self.allowed is None or ch in self.allowed) and len(self.text) < self.max_len:
                    self.text += ch
        elif self.active and event.type == pygame.KEYDOWN:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]

    def draw(self, surface, fonts):
        pygame.draw.rect(surface, PANEL, self.rect, border_radius=10)
        border = X_COLOR if self.active else (70, 75, 105)
        pygame.draw.rect(surface, border, self.rect, width=2, border_radius=10)
        if self.text:
            t = fonts['input'].render(self.text, True, TEXT)
        else:
            t = fonts['input'].render(self.placeholder, True, MUTED)
        surface.blit(t, (self.rect.x + 14, self.rect.centery - t.get_height() // 2))
        if self.active and int(time.time() * 2) % 2 == 0:       # blinking caret
            x = self.rect.x + 14 + (t.get_width() if self.text else 0) + 2
            pygame.draw.line(surface, TEXT, (x, self.rect.y + 10), (x, self.rect.bottom - 10), 2)


# ---------- the app ----------

class App:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Tic Tac Toe")
        self.screen = pygame.display.set_mode((W, H))
        self.clock = pygame.time.Clock()
        self.fonts = {
            'title': pygame.font.SysFont("helvetica,arial", 64, bold=True),
            'big': pygame.font.SysFont("helvetica,arial", 34, bold=True),
            'btn': pygame.font.SysFont("helvetica,arial", 26, bold=True),
            'input': pygame.font.SysFont("helvetica,arial", 24),
            'text': pygame.font.SysFont("helvetica,arial", 22),
            'small': pygame.font.SysFont("helvetica,arial", 17),
        }
        self.background = self.load_image("background.png", (W, H))
        self.logo = self.load_image("logo.png", None)

        # floating X's and O's behind everything
        self.floaters = [{
            'mark': random.choice('XO'),
            'x': random.uniform(0, W), 'y': random.uniform(0, H),
            'size': random.randint(30, 80),
            'speed': random.uniform(8, 28),
            'phase': random.uniform(0, 6.28),
        } for _ in range(14)]

        self.connect_q = queue.Queue()
        self.net = None
        self.me = None
        self.game = None
        self.error = ""
        self.state_t0 = time.time()
        self.state = None
        self.set_state('start')

        self.port_input = TextInput((210, 250, 180, 48), str(network.DEFAULT_PORT),
                                    "port", allowed="0123456789", max_len=5)
        self.ip_input = TextInput((150, 470, 300, 48), "", "host's IP address",
                                  allowed="0123456789.abcdefghijklmnopqrstuvwxyz-")
        self.host_btn = Button((150, 320, 300, 60), "Host a game")
        self.join_btn = Button((150, 540, 300, 60), "Join a game")
        self.cancel_btn = Button((200, 600, 200, 50), "Cancel")
        self.mode_btns = [Button((100, 230 + i * 120, 400, 95), name, MODE_HINTS[key])
                          for i, (key, name) in enumerate(MODES.items())]
        self.restart_btn = Button((60, 640, 210, 52), "Restart")
        self.menu_btn = Button((330, 640, 210, 52), "Leave game")

    # ----- assets -----

    def load_image(self, name, size):
        path = os.path.join(ASSETS, name)
        if not os.path.exists(path):
            return None
        img = pygame.image.load(path).convert_alpha()
        return pygame.transform.smoothscale(img, size) if size else img

    # ----- state -----

    def set_state(self, state):
        self.state = state
        self.state_t0 = time.time()

    def age(self):
        return time.time() - self.state_t0

    def reset_to_start(self):
        if self.net:
            self.net.close()
        self.net = None
        self.game = None
        self.me = None
        self.set_state('start')

    # ----- connecting (threads, so the window never freezes) -----

    def connect_async(self, fn, *args):
        def work():
            try:
                self.connect_q.put(('ok', fn(*args)))
            except OSError as e:
                self.connect_q.put(('err', e))
        threading.Thread(target=work, daemon=True).start()

    def begin_host(self):
        port = self.parse_port()
        if port is None:
            return
        self.error = ""
        self.me = 'X'
        self.set_state('hosting')
        self.connect_async(network.host, port)

    def begin_join(self):
        port = self.parse_port()
        ip = self.ip_input.text.strip()
        if port is None:
            return
        if not ip:
            self.error = "Enter the host's IP address."
            return
        self.error = ""
        self.me = 'O'
        self.set_state('joining')
        self.connect_async(network.join, ip, port)

    def parse_port(self):
        try:
            port = int(self.port_input.text)
            if 1 <= port <= 65535:
                return port
        except ValueError:
            pass
        self.error = "Port must be a number from 1 to 65535."
        return None

    def check_connect(self):
        try:
            status, value = self.connect_q.get_nowait()
        except queue.Empty:
            return
        if self.state not in ('hosting', 'joining'):
            if status == 'ok':          # user cancelled while it was connecting
                value.close()
            return
        if status == 'err':
            self.error = "Could not connect: {}".format(value)
            self.set_state('start')
            return
        self.net = value
        self.set_state('mode' if self.me == 'X' else 'waiting_mode')

    # ----- game -----

    def start_game(self, key):
        if self.game is not None:
            return
        self.game = Game(key)
        self.pop_times = {}           # square -> time the mark was placed
        self.fading = []              # (square, mark, time) for removed marks
        self.over_t0 = None
        self.disconnected = False
        self.set_state('board')

    def restart(self, notify):
        self.game.reset()
        self.pop_times = {}
        self.fading = []
        self.over_t0 = None
        if notify:
            self.net.send("RESTART")

    def apply_move(self, square, mark):
        if not self.game.apply_move(square, mark):
            return False
        self.pop_times[square] = time.time()
        if self.game.removed:                      # Infinite: oldest mark fades out
            self.fading.append((self.game.removed, mark, time.time()))
            self.pop_times.pop(self.game.removed, None)
        if self.game.over:
            self.over_t0 = time.time()
        return True

    def poll_network(self):
        if not self.net:
            return
        while True:
            try:
                msg = self.net.incoming.get_nowait()
            except queue.Empty:
                return
            parts = msg.split()
            if not parts:
                continue
            if parts[0] == 'MODE' and len(parts) == 2 and parts[1] in MODES:
                self.start_game(parts[1])
            elif parts[0] == 'QUIT':
                if self.game is None:
                    self.error = "The other player disconnected."
                    self.reset_to_start()
                else:
                    self.disconnected = True
                return
            elif self.game is None:
                continue
            elif parts[0] == 'MOVE' and len(parts) == 2 and parts[1].isdigit():
                self.apply_move(int(parts[1]), 'O' if self.me == 'X' else 'X')
            elif parts[0] == 'RESTART':
                self.restart(False)

    def square_at(self, pos):
        if not BOARD.collidepoint(pos):
            return None
        col = (pos[0] - BOARD.x) // CELL
        row = (pos[1] - BOARD.y) // CELL
        return int(row * 3 + col + 1)

    def winning_line(self):
        """The three squares that decided the game, or None."""
        if not self.game.over:
            return None
        for x, y, z in WINS:
            b = self.game.board
            if b[x] == b[y] == b[z] != ' ':
                return (x, y, z)
        return None

    # ----- events -----

    def handle_event(self, event):
        mouse = pygame.mouse.get_pos()
        if self.state == 'start':
            self.port_input.handle(event)
            self.ip_input.handle(event)
            if self.host_btn.clicked(event):
                self.begin_host()
            elif self.join_btn.clicked(event):
                self.begin_join()
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
                if self.ip_input.active:
                    self.begin_join()
        elif self.state in ('hosting', 'joining'):
            if self.cancel_btn.clicked(event):
                self.reset_to_start()
        elif self.state == 'mode':
            for btn, key in zip(self.mode_btns, MODES):
                if btn.clicked(event):
                    self.net.send("MODE {}".format(key))
                    self.start_game(key)
        elif self.state == 'waiting_mode':
            if self.cancel_btn.clicked(event):
                self.reset_to_start()
        elif self.state == 'board':
            if self.restart_btn.clicked(event) and not self.disconnected:
                self.restart(True)
            elif self.menu_btn.clicked(event):
                self.reset_to_start()
            elif (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                  and not self.disconnected):
                sq = self.square_at(event.pos)
                if sq and self.apply_move(sq, self.me):
                    self.net.send("MOVE {}".format(sq))

    # ----- drawing -----

    def draw_background(self):
        if self.background:
            self.screen.blit(self.background, (0, 0))
        else:
            self.screen.fill(BG)
        dt = 1 / FPS
        t = time.time()
        for f in self.floaters:
            f['y'] -= f['speed'] * dt
            if f['y'] < -100:
                f['y'] = H + 100
                f['x'] = random.uniform(0, W)
            x = f['x'] + math.sin(t + f['phase']) * 20
            draw_mark(self.screen, f['mark'], (x, f['y']), f['size'], alpha=28)

    def draw_title(self):
        # title slides down from above and settles with a little overshoot
        p = min(1.0, self.age() / 0.8)
        y = lerp(-80, 120, ease_out_back(p))
        if self.logo:
            self.screen.blit(self.logo, self.logo.get_rect(center=(W // 2, y)))
        else:
            t = self.fonts['title'].render("Tic Tac Toe", True, TEXT)
            self.screen.blit(t, t.get_rect(center=(W // 2, y)))
            # colored X and O under the title
            draw_mark(self.screen, 'X', (W // 2 - 40, y + 55), 28)
            draw_mark(self.screen, 'O', (W // 2 + 40, y + 55), 28)

    def center_text(self, text, y, font='text', color=TEXT):
        t = self.fonts[font].render(text, True, color)
        self.screen.blit(t, t.get_rect(center=(W // 2, y)))

    def dots(self):
        return "." * (int(time.time() * 2) % 4)

    def draw_start(self):
        self.draw_title()
        p = ease_out_cubic(min(1.0, max(0.0, (self.age() - 0.3) / 0.6)))
        # everything below the title fades in
        layer = pygame.Surface((W, H), pygame.SRCALPHA)
        t = self.fonts['text'].render("Port", True, MUTED)
        layer.blit(t, (150, 262))
        self.port_input.draw(layer, self.fonts)
        self.host_btn.draw(layer, self.fonts)
        pygame.draw.line(layer, (70, 75, 105), (150, 425), (450, 425), 1)
        self.ip_input.draw(layer, self.fonts)
        self.join_btn.draw(layer, self.fonts)
        layer.set_alpha(int(255 * p))
        self.screen.blit(layer, (0, 0))
        if self.error:
            self.center_text(self.error, 640, 'small', BAD)

    def draw_waiting(self, title, lines):
        self.draw_title()
        self.center_text(title + self.dots(), 300, 'big')
        for i, line in enumerate(lines):
            self.center_text(line, 360 + i * 34, 'text', MUTED)
        # spinning marks while we wait
        a = time.time() * 2
        for i, m in enumerate('XO'):
            ang = a + i * math.pi
            draw_mark(self.screen, m, (W // 2 + math.cos(ang) * 45, 490 + math.sin(ang) * 45), 26)
        self.cancel_btn.draw(self.screen, self.fonts)

    def draw_mode(self):
        self.center_text("Pick a game mode", 150, 'big')
        for i, btn in enumerate(self.mode_btns):
            # buttons slide in one after another
            p = ease_out_cubic(min(1.0, max(0.0, (self.age() - i * 0.12) / 0.45)))
            off = int((1 - p) * 300)
            r = btn.rect
            btn.rect = r.move(off, 0)
            btn.draw(self.screen, self.fonts)
            btn.rect = r

    def draw_board(self):
        g = self.game
        now = time.time()

        # status line
        if self.disconnected:
            msg, color = "Opponent disconnected", BAD
        elif g.over:
            if g.winner is None:
                msg, color = "It's a draw", MUTED
            elif g.winner == self.me:
                msg, color = "You win!", GOOD
            else:
                msg, color = "You lose", BAD
        elif g.turn == self.me:
            msg, color = "Your turn", GOOD
        else:
            msg, color = "Opponent's turn", MUTED
        self.center_text(msg, 70, 'big', color)
        self.center_text("{}  -  you are {}".format(MODES[g.mode], self.me), 108, 'small', MUTED)

        # grid lines
        for i in (1, 2):
            pygame.draw.line(self.screen, (70, 75, 105),
                             (BOARD.x + i * CELL, BOARD.y + 10), (BOARD.x + i * CELL, BOARD.bottom - 10), 4)
            pygame.draw.line(self.screen, (70, 75, 105),
                             (BOARD.x + 10, BOARD.y + i * CELL), (BOARD.right - 10, BOARD.y + i * CELL), 4)

        # hover highlight on squares you can click
        mouse = pygame.mouse.get_pos()
        sq = self.square_at(mouse)
        if (sq and g.board[sq] == ' ' and not g.over and g.turn == self.me
                and not self.disconnected):
            col, row = (sq - 1) % 3, (sq - 1) // 3
            cell = pygame.Rect(BOARD.x + col * CELL + 8, BOARD.y + row * CELL + 8, CELL - 16, CELL - 16)
            pygame.draw.rect(self.screen, PANEL, cell, border_radius=12)
            draw_mark(self.screen, self.me, cell.center, 70, alpha=70)

        # marks
        line = self.winning_line()
        for sq in range(1, 10):
            mark = g.board[sq]
            if mark == ' ':
                continue
            col, row = (sq - 1) % 3, (sq - 1) // 3
            center = (BOARD.x + col * CELL + CELL // 2, BOARD.y + row * CELL + CELL // 2)
            p = min(1.0, (now - self.pop_times.get(sq, 0)) / 0.35)
            scale = ease_out_back(p)
            alpha = 255
            # Infinite: the mark that disappears next pulses softly
            if g.mode == 'infinite' and not g.over and len(g.history[mark]) == 3 \
                    and g.history[mark][0] == sq:
                alpha = 150 + 60 * math.sin(now * 5)
            # winning line bounces
            if line and sq in line:
                scale *= 1 + 0.12 * math.sin((now - (self.over_t0 or now)) * 8)
            draw_mark(self.screen, mark, center, 100, alpha, scale)

        # marks that were removed fade and shrink away
        self.fading = [f for f in self.fading if now - f[2] < 0.5]
        for sq, mark, t0 in self.fading:
            col, row = (sq - 1) % 3, (sq - 1) // 3
            center = (BOARD.x + col * CELL + CELL // 2, BOARD.y + row * CELL + CELL // 2)
            p = (now - t0) / 0.5
            draw_mark(self.screen, mark, center, 100, 255 * (1 - p), 1 - 0.4 * p)

        self.restart_btn.draw(self.screen, self.fonts)
        self.menu_btn.draw(self.screen, self.fonts)

    def draw(self):
        self.draw_background()
        if self.state == 'start':
            self.draw_start()
        elif self.state == 'hosting':
            self.draw_waiting("Waiting for Player 2", [
                "Tell them to join with",
                "IP  {}".format(network.get_local_ip()),
                "Port  {}".format(self.port_input.text)])
        elif self.state == 'joining':
            self.draw_waiting("Connecting", ["to {}".format(self.ip_input.text)])
        elif self.state == 'mode':
            self.draw_mode()
        elif self.state == 'waiting_mode':
            self.draw_waiting("Waiting for the host to pick a mode", [])
        elif self.state == 'board':
            self.draw_board()
        pygame.display.flip()

    # ----- main loop -----

    def run(self):
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                else:
                    self.handle_event(event)
            mouse = pygame.mouse.get_pos()
            for b in (self.host_btn, self.join_btn, self.cancel_btn, self.restart_btn,
                      self.menu_btn, *self.mode_btns):
                b.update(mouse)
            self.check_connect()
            self.poll_network()
            self.draw()
            self.clock.tick(FPS)
        if self.net:
            self.net.close()
        pygame.quit()


if __name__ == "__main__":
    App().run()
