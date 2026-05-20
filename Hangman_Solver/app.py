# ============================================================
#  Hangman – Enhanced Flask App
#  Original game logic is UNTOUCHED.
#  New features are modular and checked AFTER game-over guards.
# ============================================================

from flask import Flask, render_template, request, session, redirect, url_for
import random
import time
import nltk

try:
    nltk.data.find('corpora/words.zip')
    nltk.data.find('corpora/wordnet.zip')
except LookupError:
    nltk.download('words')
    nltk.download('wordnet')

from nltk.corpus import words, wordnet

app = Flask(__name__)
app.secret_key = 'hangman_secret_key_123'

# ─────────────────────────────────────────────
#  ORIGINAL: ASCII art stages (unchanged)
# ─────────────────────────────────────────────
HANGMAN_PICS = [
    """
       -----
       |   |
           |
           |
           |
           |
    =========""",
    """
       -----
       |   |
       O   |
           |
           |
           |
    =========""",
    """
       -----
       |   |
       O   |
       |   |
           |
           |
    =========""",
    """
       -----
       |   |
       O   |
      /|   |
           |
           |
    =========""",
    """
       -----
       |   |
       O   |
      /|\\  |
           |
           |
    =========""",
    """
       -----
       |   |
       O   |
      /|\\  |
      /    |
           |
    =========""",
    """
       -----
       |   |
       O   |
      /|\\  |
      / \\  |
           |
    =========""",
]

MAX_WRONG = 6  # game ends exactly at this count (unchanged)

# ─────────────────────────────────────────────
#  NEW FEATURE 1 & 3 – MODULAR HINT SYSTEM
#  Hints unlock after every 2 wrong guesses.
#  AI-style hints are generated from WordNet.
# ─────────────────────────────────────────────
HINTS_PER_WRONG_GUESS = 2   # ← changed from 3 to 2 per requirements

HINTS_DICT = {
    "python": [
        "It is a programming language",
        "It is used for AI/ML",
        "It is named after a comedy group",
    ],
}


def build_wordnet_hints(word):
    """
    MODULE: AI-style hint generator.
    Builds up to 3 progressive hints from WordNet.
    Called once per game; results stored in session.

    FIX: Removed the "word has N letter(s)" fallback hint — the number of
    dashes already reveals the length to the player, making it useless.
    Fallbacks are now first-letter and last-letter hints instead.
    """
    synsets = sorted(wordnet.synsets(word), key=lambda s: -s.lemmas()[0].count())
    hints = []
    for syn in synsets[:2]:
        definition = syn.definition().capitalize()
        pos_map = {'n': 'noun', 'v': 'verb', 'a': 'adjective',
                   'r': 'adverb', 's': 'adjective satellite'}
        pos = pos_map.get(syn.pos(), syn.pos())
        examples = syn.examples()
        ex_text = f' — e.g. "{examples[0]}"' if examples else ''
        hints.append(f"{definition} ({pos}){ex_text}")
    # FIXED: was "The word has {len(word)} letter(s)." which is redundant
    # because the dashes already show the length. Use first letter instead.
    if len(hints) < 2:
        hints.append(f"The word starts with '{word[0].upper()}'.")
    if len(hints) < 3:
        hints.append(f"The word ends with '{word[-1].upper()}'.")
    return hints[:3]


def get_hints_for_word(word):
    """Return custom hints if available, otherwise use WordNet hints."""
    if word.lower() in HINTS_DICT:
        return list(HINTS_DICT[word.lower()])
    return build_wordnet_hints(word)


def count_visible_hints(wrong_count, total_hints):
    """How many hints should be visible given wrong_count? (1 base + 1 per 2 wrongs)"""
    if total_hints == 0:
        return 0
    revealed = 1 + (wrong_count // HINTS_PER_WRONG_GUESS)
    return min(revealed, total_hints)


def get_visible_hints(hints, wrong_count):
    """Return the slice of hints the player has earned so far."""
    return hints[:count_visible_hints(wrong_count, len(hints))]


def check_new_hint_unlocked(wrong_count, hints):
    """
    Returns a notification string if this wrong guess just unlocked a new hint.
    Called AFTER the game-over check, so it never fires on a losing guess.
    """
    if wrong_count <= 0 or wrong_count % HINTS_PER_WRONG_GUESS != 0:
        return None
    prev = count_visible_hints(wrong_count - 1, len(hints))
    curr = count_visible_hints(wrong_count, len(hints))
    if curr > prev:
        return f"💡 Hint {curr} unlocked!"
    return None


# ─────────────────────────────────────────────
#  NEW FEATURE 2 – MODULAR TIMER SYSTEM
# ─────────────────────────────────────────────
LEVEL_TIME = {'easy': 80, 'medium': 60, 'hard': 45}


def get_time_limit(level):
    """Return the time limit in seconds for the chosen difficulty."""
    return LEVEL_TIME.get(level, 60)


def is_time_expired(start_ts, time_limit):
    """
    Returns True if the timer has run out.
    Checked BEFORE any game logic so it can end the game immediately.
    """
    if start_ts is None:
        return False
    return (time.time() - start_ts) >= time_limit


def seconds_remaining(start_ts, time_limit):
    """How many whole seconds are left on the clock (floor, min 0)."""
    if start_ts is None:
        return time_limit
    elapsed = time.time() - start_ts
    return max(0, int(time_limit - elapsed))


# ─────────────────────────────────────────────
#  WORD PICKER (unchanged logic, same filters)
# ─────────────────────────────────────────────
def get_random_word(level):
    word_list = [w.lower() for w in words.words() if w.isalpha()]
    if level == 'easy':
        filtered = [w for w in word_list if 4 <= len(w) <= 6 and wordnet.synsets(w)]
    elif level == 'medium':
        filtered = [w for w in word_list if 6 < len(w) <= 8 and wordnet.synsets(w)]
    else:
        filtered = [w for w in word_list if len(w) > 8 and wordnet.synsets(w)]
    return random.choice(filtered)


# ─────────────────────────────────────────────
#  ROUTES
# ─────────────────────────────────────────────
@app.route('/')
def home():
    session.clear()
    return render_template('level.html', level_times=LEVEL_TIME)


@app.route('/set_level', methods=['POST'])
def set_level():
    level = request.form.get('level', 'medium')
    word  = get_random_word(level)
    hints = get_hints_for_word(word)

    session['word']             = word
    session['hints']            = hints
    session['guesses']          = []
    session['wrong_guess_count']= 0
    session['turns']            = MAX_WRONG
    session['level']            = level
    session['start_time']       = time.time()   # ← timer starts NOW
    session['time_limit']       = get_time_limit(level)

    return redirect(url_for('game'))


@app.route('/game', methods=['GET', 'POST'])
def game():
    # ── Load session state ──────────────────────────────────
    word        = session.get('word')
    hints       = session.get('hints', [])
    guesses     = session.get('guesses', [])
    turns       = session.get('turns', MAX_WRONG)
    level       = session.get('level', 'easy')
    wrong_count = session.get('wrong_guess_count', 0)
    start_ts    = session.get('start_time')
    time_limit  = session.get('time_limit', 60)

    if not word:
        return redirect(url_for('home'))

    message       = ''
    game_over     = False
    time_ran_out  = False

    # ══ GUARD 1: Timer expiry (checked first, before anything else) ══
    if is_time_expired(start_ts, time_limit):
        message      = f'⏰ Time\'s up! The word was "{word}".'
        game_over    = True
        time_ran_out = True
        session.clear()

    # ══ GUARD 2: Max wrong guesses (original condition, unchanged) ══
    elif turns <= 0:
        message   = f'💀 You Lose! The word was "{word}".'
        game_over = True
        session.clear()

    # ══ Normal turn processing (only if game is still alive) ══
    elif request.method == 'POST':
        guess = request.form.get('guess', '').lower().strip()

        if not guess or len(guess) != 1 or not guess.isalpha():
            message = "⚠️ Please enter a single valid letter!"
        elif guess in guesses:
            message = f"🔁 You already guessed '{guess}'!"
        else:
            guesses.append(guess)
            session['guesses'] = guesses

            if guess not in word:
                # ── Wrong guess: decrement turns (original logic) ──
                turns       -= 1
                wrong_count += 1
                session['turns']             = turns
                session['wrong_guess_count'] = wrong_count

                # ── GUARD 2 (re-check after decrement) ──
                if turns <= 0:
                    message   = f'💀 You Lose! The word was "{word}".'
                    game_over = True
                    session.clear()
                else:
                    # ── NEW: hint unlock notification (only if still alive) ──
                    unlock_msg = check_new_hint_unlocked(wrong_count, hints)
                    message = unlock_msg if unlock_msg else f"❌ '{guess}' is not in the word."
            else:
                message = f"✅ Good guess!"

    # ── Build display values ─────────────────────────────────
    display_word  = ' '.join([ch if ch in guesses else '_' for ch in word])
    stage         = HANGMAN_PICS[MAX_WRONG - turns] if turns >= 0 else HANGMAN_PICS[-1]
    visible_hints = get_visible_hints(hints, wrong_count)
    time_left     = seconds_remaining(start_ts, time_limit) if not game_over else 0

    # ── Win check (original logic, unchanged) ────────────────
    if not game_over and '_' not in display_word:
        message   = f'🎉 You Win! The word was "{word}".'
        game_over = True
        session.clear()

    return render_template(
        'index.html',
        display_word  = display_word,
        turns         = turns,
        max_turns     = MAX_WRONG,
        guesses       = guesses,
        stage         = stage,
        message       = message,
        visible_hints = visible_hints,
        level         = level,
        game_over     = game_over,
        time_left     = time_left,
        time_limit    = time_limit,
        time_ran_out  = time_ran_out,
    )


@app.route('/reset')
def reset():
    session.clear()
    return redirect(url_for('home'))


if __name__ == '__main__':
    app.run(debug=True)