"""Game rules only: board, turns, move validation, win and draw checks.
No GUI and no sockets in this file."""

WINS = [(1, 2, 3), (4, 5, 6), (7, 8, 9),
        (1, 4, 7), (2, 5, 8), (3, 6, 9),
        (1, 5, 9), (3, 5, 7)]

# key sent over the network -> name shown to the player
MODES = {
    'classic': 'Classic',
    'dontwin': "Don't Win",
    'infinite': 'Infinite',
}

MAX_MARKS = 3   # Infinite: a 4th mark removes your oldest one


class Game:
    def __init__(self, mode='classic'):
        if mode not in MODES:
            raise ValueError(f"unknown mode: {mode}")
        self.mode = mode
        self.reset()

    def reset(self):
        self.board = [' '] * 10   # index 0 unused, squares are 1..9
        self.turn = 'X'           # X always goes first
        self.moves = 0
        self.over = False
        self.winner = None        # 'X', 'O', or None
        self.removed = None       # square cleared by the last move (Infinite)
        self.history = {'X': [], 'O': []}   # order each player placed marks

    def apply_move(self, square, mark):
        """Place mark on square if legal. Returns True if the move was applied."""
        if self.over or mark != self.turn:
            return False
        if not 1 <= square <= 9 or self.board[square] != ' ':
            return False
        self.board[square] = mark
        self.history[mark].append(square)
        self.moves += 1
        self.turn = 'O' if mark == 'X' else 'X'

        self.removed = None
        if self.mode == 'infinite' and len(self.history[mark]) > MAX_MARKS:
            self.removed = self.history[mark].pop(0)
            self.board[self.removed] = ' '

        self._check_result()
        return True

    def _has_line(self, mark):
        return any(self.board[x] == self.board[y] == self.board[z] == mark
                   for x, y, z in WINS)

    def _check_result(self):
        for mark in ('X', 'O'):
            if self._has_line(mark):
                self.over = True
                # Don't Win: making three in a row means you lose
                if self.mode == 'dontwin':
                    self.winner = 'O' if mark == 'X' else 'X'
                else:
                    self.winner = mark
                return
        # Infinite never fills the board, so it has no draw
        if self.mode != 'infinite' and self.moves == 9:
            self.over = True

    @property
    def is_draw(self):
        return self.over and self.winner is None
