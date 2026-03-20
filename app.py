"""Typing game TUI — a Python/Textual clone of o4t."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from pathlib import Path

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Center, Horizontal, Vertical
from textual.reactive import reactive
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Footer, Label, Static

# ---------------------------------------------------------------------------
# Word list — loaded from words.txt next to this file
# ---------------------------------------------------------------------------
_WORDS_FILE = Path(__file__).parent / "words.txt"
WORDS: list[str] = [w for w in _WORDS_FILE.read_text().split() if w]


def pick_words(n: int = 200) -> list[str]:
    return random.choices(WORDS, k=n)


# ---------------------------------------------------------------------------
# Score
# ---------------------------------------------------------------------------
@dataclass
class Score:
    character_hits: int = 0
    character_misses: int = 0
    character_matches: int = 0
    character_mismatches: int = 0
    accuracy: float = 0.0
    wpm: float = 0.0
    num_words: int = 0
    best_streak: int = 0
    current_streak: int = 0

    @property
    def is_perfect(self) -> bool:
        return self.character_misses == 0 and self.num_words > 0


# ---------------------------------------------------------------------------
# Themes
# ---------------------------------------------------------------------------
@dataclass
class Theme:
    name: str
    bg: str
    fg: str
    primary: str
    secondary: str
    success: str
    error: str
    dim: str


THEMES: list[Theme] = [
    Theme("dracula",          "#282a36", "#f8f8f2", "#bd93f9", "#8be9fd", "#50fa7b", "#ff5555", "#6272a4"),
    Theme("catppuccin-mocha", "#1e1e2e", "#cdd6f4", "#89b4fa", "#cba6f7", "#a6e3a1", "#f38ba8", "#585b70"),
    Theme("nord",             "#2e3440", "#d8dee9", "#88c0d0", "#b48ead", "#a3be8c", "#bf616a", "#4c566a"),
    Theme("gruvbox",          "#282828", "#ebdbb2", "#fabd2f", "#8ec07c", "#b8bb26", "#fb4934", "#a89984"),
    Theme("tokyo-night",      "#1a1b26", "#c0caf5", "#7aa2f7", "#ff4499", "#9ece6a", "#f7768e", "#565f89"),
    Theme("monokai",          "#272822", "#f8f8f2", "#f92672", "#ae81ff", "#a6e22e", "#fd971f", "#75715e"),
]


# ---------------------------------------------------------------------------
# Words display widget
# ---------------------------------------------------------------------------
class WordsDisplay(Widget):
    """Renders the words the user needs to type with per-character styling."""

    DEFAULT_CSS = """
    WordsDisplay {
        width: 100%;
        height: auto;
        min-height: 5;
        padding: 0 4;
        content-align: left top;
    }
    """

    def __init__(self) -> None:
        super().__init__()
        self.words: list[str] = []
        self.current_word_idx: int = 0
        self.user_input: str = ""
        self.attempts: list[str] = []
        self.theme: Theme = THEMES[0]

    def render_line_markup(self) -> str:
        """Build Rich markup for all words."""
        parts: list[str] = []

        for i, word in enumerate(self.words):
            if i < self.current_word_idx:
                # Already attempted word
                attempt = self.attempts[i] if i < len(self.attempts) else ""
                parts.append(self._style_attempted(word, attempt))
            elif i == self.current_word_idx:
                # Current word being typed
                parts.append(self._style_current(word, self.user_input))
            else:
                # Upcoming word
                parts.append(f"[{self.theme.dim}]{self._escape(word)}[/]")

        return " ".join(parts)

    def _style_current(self, word: str, user_input: str) -> str:
        chars: list[str] = []
        for j, expected in enumerate(word):
            escaped = self._escape(expected)
            if j < len(user_input):
                if user_input[j] == expected:
                    chars.append(f"[bold {self.theme.success}]{escaped}[/]")
                else:
                    chars.append(f"[bold {self.theme.error}]{escaped}[/]")
            elif j == len(user_input):
                # Cursor position
                chars.append(f"[reverse {self.theme.secondary}]{escaped}[/]")
            else:
                chars.append(f"[{self.theme.fg}]{escaped}[/]")

        # Extra chars typed beyond word length
        if len(user_input) > len(word):
            extra = user_input[len(word):]
            chars.append(f"[strike {self.theme.error}]{self._escape(extra)}[/]")

        return "".join(chars)

    def _style_attempted(self, word: str, attempt: str) -> str:
        chars: list[str] = []
        for j, expected in enumerate(word):
            escaped = self._escape(expected)
            if j < len(attempt):
                if attempt[j] == expected:
                    chars.append(f"[{self.theme.success}]{escaped}[/]")
                else:
                    chars.append(f"[{self.theme.error} underline]{escaped}[/]")
            else:
                # Missed chars
                chars.append(f"[{self.theme.error} underline]{escaped}[/]")
        # Extra chars
        if len(attempt) > len(word):
            extra = attempt[len(word):]
            chars.append(f"[strike {self.theme.error}]{self._escape(extra)}[/]")
        return "".join(chars)

    @staticmethod
    def _escape(text: str) -> str:
        return text.replace("[", "\\[").replace("]", "\\]")

    def render(self):  # noqa: D401 – Textual API
        from rich.text import Text
        from rich.markup import render as render_markup
        try:
            return render_markup(self.render_line_markup())
        except Exception:
            return Text(self.render_line_markup())

    def refresh_words(self) -> None:
        self.refresh()


# ---------------------------------------------------------------------------
# Game Screen
# ---------------------------------------------------------------------------
class GameScreen(Screen):
    BINDINGS = [
        Binding("escape", "quit_app", "Quit", show=True),
        Binding("tab", "restart", "Restart", show=True),
    ]

    DEFAULT_CSS = """
    GameScreen {
        layout: vertical;
    }
    #header {
        dock: top;
        height: 1;
        padding: 0 2;
    }
    #header .title {
        text-style: bold;
    }
    #timer-row {
        height: 1;
        padding: 0 6;
        margin-top: 1;
    }
    #words-container {
        height: auto;
        min-height: 5;
        max-height: 12;
        overflow-y: hidden;
    }
    #footer-bar {
        dock: bottom;
        height: 1;
        padding: 0 2;
    }
    """

    def __init__(self, game_time: int = 30, theme: Theme | None = None) -> None:
        super().__init__()
        self.game_time = game_time
        self.theme = theme or THEMES[0]
        self.words: list[str] = pick_words(200)
        self.current_word_idx = 0
        self.user_input = ""
        self.attempts: list[str] = []
        self.game_active = False
        self.start_time: float = 0.0
        self.score = Score()
        self._time_remaining = game_time

    def compose(self) -> ComposeResult:
        yield Static(f"[bold {self.theme.primary}]typing[/] [dim]v0.1[/]", id="header")
        yield Static(self._timer_text(), id="timer-row")
        words_widget = WordsDisplay()
        words_widget.id = "words-display"
        yield words_widget
        yield Static(self._footer_text(), id="footer-bar")

    def on_mount(self) -> None:
        self._apply_theme()
        self._sync_words_widget()
        self.set_interval(1 / 30, self._tick)

    def _apply_theme(self) -> None:
        self.styles.background = self.theme.bg
        for w in self.query("Static"):
            w.styles.color = self.theme.fg
            w.styles.background = self.theme.bg

        wd = self.query_one("#words-display", WordsDisplay)
        wd.styles.background = self.theme.bg

    def _timer_text(self) -> str:
        secs = max(0, self._time_remaining)
        style = f"bold {self.theme.primary}"
        if not self.game_active:
            style = f"dim {self.theme.primary}"
        if secs <= 3 and self.game_active:
            style += " underline"
        return f"[{style}]{secs}[/]"

    def _footer_text(self) -> str:
        acc_str = "-"
        wpm_str = "-"
        if self.game_active and self.score.accuracy > 0:
            acc_str = f"{self.score.accuracy * 100:.0f}%"
        if self.game_active and self.score.wpm > 0:
            wpm_str = f"{self.score.wpm:.0f}"
        return (
            f"[bold {self.theme.primary}]ESC[/] [{self.theme.dim}]quit  [/]"
            f"[bold {self.theme.primary}]TAB[/] [{self.theme.dim}]restart[/]"
            f"    [{self.theme.primary}]acc[/] [{self.theme.dim}]{acc_str}[/]"
            f"  [{self.theme.primary}]wpm[/] [{self.theme.dim}]{wpm_str}[/]"
        )

    def _tick(self) -> None:
        if self.game_active:
            elapsed = time.monotonic() - self.start_time
            self._time_remaining = max(0, self.game_time - int(elapsed))
            self._refresh_score()
            self.query_one("#timer-row", Static).update(self._timer_text())
            self.query_one("#footer-bar", Static).update(self._footer_text())
            if self._time_remaining <= 0:
                self.game_active = False
                self._show_results()

    def _refresh_score(self) -> None:
        matches = 0
        mismatches = 0
        correct_words = 0

        for i, word in enumerate(self.words):
            if i > self.current_word_idx:
                break
            attempt = self.user_input if i == self.current_word_idx else (
                self.attempts[i] if i < len(self.attempts) else ""
            )
            word_hits = 0
            for ec, uc in zip(word, attempt):
                if ec == uc:
                    matches += 1
                    word_hits += 1
                else:
                    mismatches += 1
            if word_hits == len(word):
                correct_words += 1

        hits = self.score.character_hits
        misses = self.score.character_misses
        total = hits + misses
        accuracy = hits / total if total > 0 else 0.0

        elapsed_secs = time.monotonic() - self.start_time if self.start_time > 0 else 1.0
        wpm = ((matches + correct_words) / 5.0) * (60.0 / elapsed_secs) if elapsed_secs > 0 else 0.0

        self.score.character_matches = matches
        self.score.character_mismatches = mismatches
        self.score.accuracy = accuracy
        self.score.wpm = wpm
        self.score.num_words = correct_words

    def _show_results(self) -> None:
        self._refresh_score()
        self.app.push_screen(ResultsScreen(self.score, self.theme, self.game_time))

    def _sync_words_widget(self) -> None:
        wd = self.query_one("#words-display", WordsDisplay)
        wd.words = self.words
        wd.current_word_idx = self.current_word_idx
        wd.user_input = self.user_input
        wd.attempts = self.attempts
        wd.theme = self.theme
        wd.refresh_words()

    def on_key(self, event) -> None:
        key = event.key

        if key == "escape":
            self.app.exit()
            return
        if key == "tab":
            self.action_restart()
            return

        if key == "space":
            event.prevent_default()
            event.stop()
            if self.user_input:
                self.attempts.append(self.user_input)
                self.current_word_idx += 1
                self.user_input = ""
                self._sync_words_widget()
            return

        if key == "backspace":
            event.prevent_default()
            event.stop()
            if self.user_input:
                self.user_input = self.user_input[:-1]
            elif self.current_word_idx > 0:
                prev = self.attempts[self.current_word_idx - 1] if self.current_word_idx - 1 < len(self.attempts) else ""
                prev_word = self.words[self.current_word_idx - 1]
                if prev != prev_word:
                    self.current_word_idx -= 1
                    self.user_input = self.attempts.pop()
            self._sync_words_widget()
            return

        if key == "ctrl+w":
            event.prevent_default()
            event.stop()
            self.user_input = ""
            self._sync_words_widget()
            return

        # Regular character
        if event.character and len(event.character) == 1 and event.character.isprintable():
            event.prevent_default()
            event.stop()
            char = event.character

            if not self.game_active:
                self.game_active = True
                self.start_time = time.monotonic()

            current_word = self.words[self.current_word_idx]
            cursor_pos = len(self.user_input)
            if cursor_pos < len(current_word):
                if char == current_word[cursor_pos]:
                    self.score.character_hits += 1
                    self.score.current_streak += 1
                else:
                    self.score.character_misses += 1
                    self.score.current_streak = 0
            else:
                self.score.character_misses += 1
                self.score.current_streak = 0

            self.score.best_streak = max(self.score.best_streak, self.score.current_streak)
            self.user_input += char
            self._sync_words_widget()

    def action_quit_app(self) -> None:
        self.app.exit()

    def action_restart(self) -> None:
        self.words = pick_words(200)
        self.current_word_idx = 0
        self.user_input = ""
        self.attempts = []
        self.game_active = False
        self.start_time = 0.0
        self.score = Score()
        self._time_remaining = self.game_time
        self.query_one("#timer-row", Static).update(self._timer_text())
        self.query_one("#footer-bar", Static).update(self._footer_text())
        self._sync_words_widget()


# ---------------------------------------------------------------------------
# Results screen
# ---------------------------------------------------------------------------
class ResultsScreen(Screen):
    BINDINGS = [
        Binding("escape", "quit_app", "Quit", show=True),
        Binding("tab", "restart", "Restart", show=True),
    ]

    DEFAULT_CSS = """
    ResultsScreen {
        layout: vertical;
        align: center middle;
    }
    #results-header {
        dock: top;
        height: 1;
        padding: 0 2;
    }
    #results-body {
        align: center middle;
        height: auto;
        width: 100%;
        padding: 2 4;
    }
    .result-row {
        height: 3;
        align: center middle;
        width: 100%;
    }
    .result-cell {
        width: 16;
        height: 3;
        content-align: center middle;
        text-align: center;
    }
    #perfect-label {
        width: 100%;
        height: 1;
        text-align: center;
        content-align: center middle;
        margin-bottom: 1;
    }
    #results-footer {
        dock: bottom;
        height: 1;
        padding: 0 2;
    }
    """

    def __init__(self, score: Score, theme: Theme, game_time: int) -> None:
        super().__init__()
        self.score = score
        self.theme = theme
        self.game_time = game_time

    def compose(self) -> ComposeResult:
        yield Static(f"[bold {self.theme.primary}]typing[/] [dim]v0.1[/]", id="results-header")

        with Vertical(id="results-body"):
            if self.score.is_perfect:
                yield Static(f"[italic {self.theme.secondary}]Perfect![/]", id="perfect-label")

            with Horizontal(classes="result-row"):
                yield Static(self._cell(f"{self.score.wpm:.0f}", "wpm"), classes="result-cell")
                yield Static(self._cell(f"{self.score.accuracy * 100:.0f}%", "accuracy"), classes="result-cell")
                yield Static(self._cell(str(self.score.character_hits), "hits"), classes="result-cell")

            with Horizontal(classes="result-row"):
                yield Static(self._cell(str(self.score.character_misses), "misses"), classes="result-cell")
                yield Static(self._cell(str(self.score.best_streak), "streak"), classes="result-cell")
                yield Static(self._cell(str(self.score.num_words), "words"), classes="result-cell")

        yield Static(
            f"[bold {self.theme.primary}]ESC[/] [{self.theme.dim}]quit  [/]"
            f"[bold {self.theme.primary}]TAB[/] [{self.theme.dim}]restart[/]",
            id="results-footer",
        )

    def on_mount(self) -> None:
        self.styles.background = self.theme.bg
        for w in self.query("Static"):
            w.styles.color = self.theme.fg
            w.styles.background = self.theme.bg

    def _cell(self, value: str, label: str) -> str:
        return f"[bold {self.theme.primary}]{value}[/]\n[dim]{label}[/]"

    def on_key(self, event) -> None:
        if event.key == "escape":
            self.app.exit()
        elif event.key == "tab":
            self.app.pop_screen()
            if isinstance(self.app.screen, GameScreen):
                self.app.screen.action_restart()

    def action_quit_app(self) -> None:
        self.app.exit()

    def action_restart(self) -> None:
        self.app.pop_screen()
        if isinstance(self.app.screen, GameScreen):
            self.app.screen.action_restart()


# ---------------------------------------------------------------------------
# Main App
# ---------------------------------------------------------------------------
class TypingApp(App):
    CSS = """
    Screen {
        overflow: hidden;
    }
    """
    TITLE = "typing"
    BINDINGS = [
        Binding("ctrl+t", "next_theme", "Theme", show=False),
    ]

    def __init__(self, game_time: int = 30, theme_name: str = "dracula") -> None:
        super().__init__()
        self.game_time = game_time
        self.theme_idx = 0
        for i, t in enumerate(THEMES):
            if t.name == theme_name:
                self.theme_idx = i
                break
        self.active_theme = THEMES[self.theme_idx]

    def on_mount(self) -> None:
        self.push_screen(GameScreen(self.game_time, self.active_theme))

    def action_next_theme(self) -> None:
        self.theme_idx = (self.theme_idx + 1) % len(THEMES)
        self.active_theme = THEMES[self.theme_idx]
        # Restart game screen with new theme
        self.pop_screen()
        self.push_screen(GameScreen(self.game_time, self.active_theme))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Terminal typing game")
    parser.add_argument("-t", "--time", type=int, default=30, help="Game duration in seconds")
    parser.add_argument("--theme", type=str, default="dracula",
                        choices=[t.name for t in THEMES], help="Color theme")
    args = parser.parse_args()

    app = TypingApp(game_time=args.time, theme_name=args.theme)
    app.run()
