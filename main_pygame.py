"""Tic Tac Toe over sockets, pygame version. Just run:  python main_pygame.py

Screens: start (host or join) -> mode picker (host) / waiting (joiner) -> board.
Uses game.py for the rules and network.py for the sockets, same as main.py.

Optional art from Figma: drop PNGs in an assets/ folder next to this file
  assets/background.png   full-window background (600x720)
  assets/logo.png         replaces the "Tic Tac Toe" title text
Everything still works (and animates) without them.
"""

import functools
import math
import os
import queue
import random
import threading
import time

import pygame

import network
import background_fx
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

# Retro pixel font (Press Start 2P, free under the SIL Open Font License), kept in assets/
# so every player sees the same font. Sizes of 8, 16, 24, 32, 40 look sharpest.
FONT_FILE = os.path.join(ASSETS, "PressStart2P-Regular.ttf")
SIZES = {'title': 40, 'big': 24, 'btn': 16, 'input': 16, 'text': 16, 'small': 10}


@functools.lru_cache(maxsize=None)
def load_font(size):
    if os.path.exists(FONT_FILE):
        return pygame.font.Font(FONT_FILE, size)
    return pygame.font.SysFont("helvetica,arial", int(size * 1.4), bold=True)   # fallback

MODE_HINTS = {
    'classic': "Three in a row wins",
    'dontwin': "Three in a row loses",
    'infinite': "3 marks each, your oldest vanishes",
}

# the road from the coliseum door down toward the player (screen pixels, where his feet go)
WALK_PATH = [(300, 410), (262, 440), (268, 472), (296, 520), (332, 568), (352, 616), (348, 650), (330, 690)]
WALK_SPEED = 45      # pixels per second
WALK_PAUSE = 1.2     # seconds he stands still at each end of the road
SWORDS_SCALE = 3     # whole numbers only (2, 3 or 4) so the pixels stay sharp

# dark box drawn behind text and controls so they stay readable over the background art.
# 45% transparent = 55% opaque = 140 out of 255. Change this number to make the boxes lighter or darker.
PANEL_ALPHA = int(255 * 0.55)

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


_mark_base = {}         # file name -> picture at 1x (False if the file is missing)
_mark_cache = {}        # (file name, width in px) -> scaled copy
MARK_FILES = {'X': 'swords.png', 'O': 'o.png'}      # your drawings; the game draws its own if a file is missing


def mark_surface(mark, width):
    """Your X (crossed swords) or O art, enlarged with hard pixel edges. None if the file is missing."""
    name = MARK_FILES[mark]
    if name not in _mark_base:
        path = os.path.join(ASSETS, name)
        _mark_base[name] = pygame.image.load(path).convert_alpha() if os.path.exists(path) else False
    base = _mark_base[name]
    if not base:
        return None
    if (name, width) not in _mark_cache:
        w, h = base.get_size()
        _mark_cache[(name, width)] = pygame.transform.scale(base, (width, max(1, round(width * h / w))))
    return _mark_cache[(name, width)]


def mark_art_width(mark):
    """Width of the X or O drawing in art pixels (swords 25, O 23), or 0 if the file is missing."""
    img = mark_surface(mark, 1000)
    return 0 if img is None else {'X': 25, 'O': 23}[mark]


def draw_mark(surface, mark, center, size, alpha=255, scale=1.0):
    """Draw an X or an O so it can pop and fade. They are your pictures (swords.png and o.png);
    if a file is missing the game draws two lines or a circle instead."""
    s = int(size * scale)
    if s < 4:
        return
    base_w = mark_art_width(mark)
    if base_w:
        # at rest, use a whole-number zoom so the pixels stay perfectly square;
        # while popping in or fading out any size is fine
        width = base_w * max(1, round(s / base_w)) if scale == 1.0 else s
        img = mark_surface(mark, width)
        img.set_alpha(max(0, min(255, int(alpha))))
        surface.blit(img, img.get_rect(center=center))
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


def load_pixel_art(name, scale):
    """Load a 1x pixel-art PNG from assets/ and enlarge it by a whole number,
    with hard edges (no smoothing). Returns None if the file isn't there."""
    path = os.path.join(ASSETS, name)
    if not os.path.exists(path):
        return None
    img = pygame.image.load(path).convert_alpha()
    return pygame.transform.scale(img, (img.get_width() * scale, img.get_height() * scale))


def draw_panel(surface, rect, alpha=PANEL_ALPHA):
    rect = pygame.Rect(rect)
    box = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(box, (10, 12, 22, alpha), box.get_rect(), border_radius=18)
    pygame.draw.rect(box, (120, 126, 160, min(255, alpha + 40)), box.get_rect(), width=2, border_radius=18)
    surface.blit(box, rect.topleft)


class Button:
    def __init__(self, rect, label, sub=None, art=None, art_scale=7):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.sub = sub
        self.hover = 0.0          # 0..1, eased toward the target each frame
        # optional pixel-art picture; if the file is missing we draw the plain button
        self.img = load_pixel_art(art, art_scale) if art else None
        if self.img:
            self.rect = self.img.get_rect(center=self.rect.center)
            self.img_lit = self.img.copy()            # brighter copy for hover
            self.img_lit.fill((40, 40, 40, 0), special_flags=pygame.BLEND_RGB_ADD)
            self.lift = art_scale // 2                # moves up a bit on hover

    def update(self, mouse):
        target = 1.0 if self.rect.collidepoint(mouse) else 0.0
        self.hover = lerp(self.hover, target, 0.25)

    def clicked(self, event):
        return (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                and self.rect.collidepoint(event.pos))

    def draw(self, surface, fonts):
        if self.img:
            pos = self.rect.move(0, -self.lift if self.hover > 0.5 else 0)
            surface.blit(self.img, pos)
            if self.hover > 0.05:
                lit = self.img_lit.copy()
                lit.set_alpha(int(255 * self.hover))
                surface.blit(lit, pos)
            return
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
            for ch in event.text.upper():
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
        pygame.display.set_caption("X O ARENA")
        self.screen = pygame.display.set_mode((W, H))
        self.clock = pygame.time.Clock()
        self.fonts = {name: load_font(size) for name, size in SIZES.items()}
        self.background = self.load_image("background.png", (W, H))
        # gladiator mascot: 4x matches the background's art-pixel size; the right one is mirrored
        self.gladiator = load_pixel_art("gladiator.png", 4)
        self.gladiator_flip = pygame.transform.flip(self.gladiator, True, False) if self.gladiator else None
        self.walker_imgs = {k: load_pixel_art("gladiator.png", k) for k in (1, 2)}      # bigger as he comes closer
        self.walk_t0 = time.time()
        self.gladiator_far = load_pixel_art("gladiator.png", 2)      # half size reads as "further away"
        self.gladiator_far_flip = (pygame.transform.flip(self.gladiator_far, True, False)
                                   if self.gladiator_far else None)
        # crossed swords between the X and the O under the title
        self.swords = load_pixel_art("swords.png", SWORDS_SCALE)
        self.fx = None
        if self.background and background_fx.ANIMATE_BACKGROUND:
            self.fx = background_fx.BackgroundFX(os.path.join(ASSETS, "background.png"), (W, H))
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
        self.attempt = 0              # counts connection tries, to ignore old ones
        self.pending_sock = None      # socket still connecting to the relay (so Cancel can close it)
        self.room_code = None         # code the host shows to the other player
        self.net = None
        self.me = None
        self.game = None
        self.error = ""
        self.state_t0 = time.time()
        self.state = None
        self.set_state('start')

        # room code typed by the player who joins (letters only, always upper case)
        self.code_input = TextInput((150, 470, 300, 48), "", "ROOM CODE",
                                    allowed="ABCDEFGHIJKLMNOPQRSTUVWXYZ", max_len=network.CODE_LEN)
        self.host_btn = Button((150, 330, 300, 60), "Host a game", art="btn_host.png")
        self.join_btn = Button((150, 548, 300, 60), "Join a game", art="join.png")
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
        if not size:
            return img
        if size[0] % img.get_width() == 0 and size[1] % img.get_height() == 0:
            return pygame.transform.scale(img, size)          # whole-number zoom: keep pixels sharp
        return pygame.transform.smoothscale(img, size)

    # ----- state -----

    def set_state(self, state):
        self.state = state
        self.state_t0 = time.time()

    def age(self):
        return time.time() - self.state_t0

    def reset_to_start(self):
        self.attempt += 1                  # any connection still being made is now stale
        self.close_pending()
        if self.net:
            self.net.close()
        self.net = None
        self.game = None
        self.me = None
        self.room_code = None
        self.set_state('start')

    def close_pending(self):
        if self.pending_sock:
            try:
                self.pending_sock.close()  # makes a waiting thread stop at once
            except OSError:
                pass
            self.pending_sock = None

    # ----- connecting through the relay (threads, so the window never freezes) -----

    def connect_async(self, fn, *args):
        self.attempt += 1
        mine = self.attempt

        def work():
            try:
                self.connect_q.put((mine, 'ok', fn(*args)))
            except OSError as e:
                self.connect_q.put((mine, 'err', e))
        threading.Thread(target=work, daemon=True).start()

    def relay_progress(self, kind, value):
        """Called from the connecting thread."""
        if kind == 'socket':
            self.pending_sock = value
        elif kind == 'room':
            self.room_code = value

    def begin_host(self):
        self.error = ""
        self.me = 'X'
        self.room_code = None
        self.set_state('hosting')
        self.connect_async(network.host_relay, self.relay_progress)

    def begin_join(self):
        code = self.code_input.text.strip()
        if len(code) != network.CODE_LEN:
            self.error = "Type the {}-letter room code.".format(network.CODE_LEN)
            return
        self.error = ""
        self.me = 'O'
        self.set_state('joining')
        self.connect_async(network.join_relay, code)

    def check_connect(self):
        try:
            mine, status, value = self.connect_q.get_nowait()
        except queue.Empty:
            return
        if mine != self.attempt or self.state not in ('hosting', 'joining'):
            if status == 'ok':          # cancelled while it was connecting
                value.close()
            return
        self.pending_sock = None
        if status == 'err':
            self.error = self.friendly_error(value)
            self.room_code = None
            self.set_state('start')
            return
        self.net = value
        self.set_state('mode' if self.me == 'X' else 'waiting_mode')

    @staticmethod
    def friendly_error(e):
        if isinstance(e, (ConnectionRefusedError, TimeoutError)) or 'timed out' in str(e):
            return "Can't reach the game server ({}:{}).".format(network.RELAY_HOST, network.RELAY_PORT)
        return "Could not connect: {}".format(e)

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
            self.code_input.handle(event)
            if self.host_btn.clicked(event):
                self.begin_host()
            elif self.join_btn.clicked(event):
                self.begin_join()
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
                if self.code_input.active:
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
        if self.fx:
            self.fx.draw(self.screen, time.time())
            return
        if self.background:
            self.screen.blit(self.background, (0, 0))
            return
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
            t = self.fonts['title'].render("X O ARENA", True, TEXT)
            self.screen.blit(t, t.get_rect(center=(W // 2, y)))
            # under the title: your crossed swords (X) and your O, same size, bobbing in turns
            step = int(time.time() * 2) % 2                         # one art pixel up or down, like the gladiators
            x_img = mark_surface('X', 25 * SWORDS_SCALE)
            o_img = mark_surface('O', 23 * SWORDS_SCALE)
            if x_img:
                self.screen.blit(x_img, x_img.get_rect(center=(W // 2 - 48, y + 55 - SWORDS_SCALE * step // 2)))
            else:
                draw_mark(self.screen, 'X', (W // 2 - 48, y + 55), 28)
            if o_img:
                self.screen.blit(o_img, o_img.get_rect(center=(W // 2 + 48, y + 55 - SWORDS_SCALE * (1 - step) // 2)))
            else:
                draw_mark(self.screen, 'O', (W // 2 + 48, y + 55), 28)

    def center_text(self, text, y, font='text', color=TEXT):
        size = SIZES[font]
        f = load_font(size)
        while f.size(text)[0] > W - 40 and size > 8:     # long text: shrink until it fits
            size -= 2
            f = load_font(size)
        t = f.render(text, True, color)
        self.screen.blit(t, t.get_rect(center=(W // 2, y)))

    def dots(self):
        return "." * (int(time.time() * 2) % 4)

    def draw_start(self):
        draw_panel(self.screen, (90, 62, 420, 150))
        self.draw_title()
        p = ease_out_cubic(min(1.0, max(0.0, (self.age() - 0.3) / 0.6)))
        # everything below the title fades in
        layer = pygame.Surface((W, H), pygame.SRCALPHA)
        draw_panel(layer, (130, 296, 340, 370))
        self.host_btn.draw(layer, self.fonts)
        pygame.draw.line(layer, (70, 75, 105), (150, 425), (450, 425), 1)
        t = self.fonts['small'].render("or join a friend's game", True, MUTED)
        layer.blit(t, t.get_rect(center=(W // 2, 448)))
        self.code_input.draw(layer, self.fonts)
        self.join_btn.draw(layer, self.fonts)
        layer.set_alpha(int(255 * p))
        self.draw_walker(self.screen, p)        # behind the translucent box, so it dims him
        self.screen.blit(layer, (0, 0))
        self.draw_gladiators(p)
        if self.error:                       # wrapped to fit inside the box, between the gladiators
            import textwrap
            for i, line in enumerate(textwrap.wrap(self.error, 30)[:3]):
                self.center_text(line, 630 + i * 15, 'small', BAD)

    def draw_walker(self, surf, fade=1.0):
        """A gladiator walks down the road from the coliseum and back up, getting bigger as he nears."""
        if not self.walker_imgs.get(1):
            return
        pts = WALK_PATH
        seg = [((pts[i + 1][0] - pts[i][0]) ** 2 + (pts[i + 1][1] - pts[i][1]) ** 2) ** 0.5
               for i in range(len(pts) - 1)]
        total = sum(seg)
        leg_time = total / WALK_SPEED
        t = time.time() - self.walk_t0
        half = leg_time + WALK_PAUSE
        u = t % (2 * half)
        going_down = u < half
        leg = u if going_down else u - half
        moving = leg < leg_time
        d = min(leg, leg_time) * WALK_SPEED
        if not going_down:
            d = total - d
        x, y = pts[-1]
        for i, length in enumerate(seg):                  # find where along the road he is
            if d <= length:
                f = d / length if length else 0
                x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f
                y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f
                break
            d -= length
        scale = 1 if y < 480 else 2                       # far = small, near = bigger
        img = self.walker_imgs[scale]
        step = int(t * 4) % 2 if moving else 0            # little hop with each step
        img.set_alpha(int(255 * fade))
        surf.blit(img, img.get_rect(midbottom=(int(x), int(y) - step * scale)))

    def draw_gladiators(self, fade=1.0):
        """Gladiators bob in place (one art pixel up and down). Big ones stand in front,
        small ones are further away."""
        if not self.gladiator:
            return
        t = time.time()
        gw, gh = self.gladiator.get_size()
        fw, fh = self.gladiator_far.get_size()
        # (picture, x, y of the feet-line top-left, bob size in px, phase in seconds)
        spots = [
            (self.gladiator,          18,              H - gh - 14, 4, 0.00),   # front left
            (self.gladiator_flip,     W - 18 - gw,     H - gh - 14, 4, 0.35),   # front right
            (self.gladiator_far,      28,              548,         2, 0.15),   # back left
            (self.gladiator_far_flip, W - 28 - fw,     548,         2, 0.60),   # back right
        ]
        for img, x, y, amp, phase in spots:
            bob = amp * (int((t + phase) * 2) % 2)
            img.set_alpha(int(255 * fade))
            self.screen.blit(img, (x, y - bob))

    def draw_waiting(self, title, lines):
        draw_panel(self.screen, (90, 62, 420, 150))
        draw_panel(self.screen, (15, 250, 570, 420))
        self.draw_title()
        self.center_text(title + self.dots(), 300, 'big')
        for i, line in enumerate(lines):
            self.center_text(line, 360 + i * 34, 'text', MUTED)
        # spinning marks while we wait
        a = time.time() * 2
        for i, m in enumerate('XO'):
            ang = a + i * math.pi
            draw_mark(self.screen, m, (W // 2 + math.cos(ang) * 45, 515 + math.sin(ang) * 45), 26)
        self.cancel_btn.draw(self.screen, self.fonts)

    def draw_mode(self):
        draw_panel(self.screen, (60, 100, 480, 520))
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
        draw_panel(self.screen, (100, 24, 400, 92))             # status text
        draw_panel(self.screen, BOARD.inflate(30, 30))          # the board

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
        self.center_text(msg, 64, "big", color)
        self.center_text("{}  -  you are {}".format(MODES[g.mode], self.me), 98, "small", MUTED)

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
            if self.room_code:
                self.draw_waiting("Waiting for Player 2", ["Tell your friend this room code:"])
                self.center_text(self.room_code, 412, 'title', GOOD)
            else:
                self.draw_waiting("Connecting to the server", [])
        elif self.state == 'joining':
            self.draw_waiting("Joining room " + self.code_input.text, [])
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
