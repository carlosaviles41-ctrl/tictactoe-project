"""Game rules only: board, turns, move validation, win and draw checks.
No GUI and no sockets in this file."""

WINS = [(1, 2, 3), (4, 5, 6), (7, 8, 9),
        (1, 4, 7), (2, 5, 8), (3, 6, 9),
        (1, 5, 9), (3, 5, 7)]


class Game:
    def __init__(self):
        self.reset()

    def reset(self):
        self.board = [' '] * 10   # index 0 unused, squares are 1..9
        self.turn = 'X'           # X always goes first
        self.moves = 0
        self.over = False
        self.winner = None        # 'X', 'O', or None

    def apply_move(self, square, mark):
        """Place mark on square if legal. Returns True if the move was applied."""
        if self.over or mark != self.turn:
            return False
        if not 1 <= square <= 9 or self.board[square] != ' ':
            return False
        self.board[square] = mark
        self.moves += 1
        self.turn = 'O' if mark == 'X' else 'X'
        self._check_result()
        return True

    def _check_result(self):
        for mark in ('X', 'O'):
            for x, y, z in WINS:
                if self.board[x] == self.board[y] == self.board[z] == mark:
                    self.winner = mark
                    self.over = True
                    return
        if self.moves == 9:
            self.over = True

    @property
    def is_draw(self):
        return self.over and self.winner is None
