"""Python Casino - Blackjack, Texas Hold'em, Roulette and Slots.

Run with:  python casino.py
Version 1.1, 2026-11-12, Public Release

Features
--------
* Player profiles with a persistent chip balance (create, switch, rename, delete).
* Four games: Blackjack, Texas Hold'em (vs. computer opponents), Roulette, Slots.
* Statistics per game, a leaderboard across all players, and recent round history.
* A bank that gives free chips to players who run low, and expects repayment with interest.
* Progress is saved to a JSON file after every round and loaded on the next run.

Save file: casino_data.json (relative path - created next to where you run the program)
---------------------------------------------------------------------------------------
{
  "players": {
    "<player name>": {
      "balance": 1000,                       # whole chips, never negative
      "games": {                             # one entry per game name
        "blackjack": {"played": 0, "won": 0, "lost": 0, "pushed": 0, "net": 0},
        "holdem":    {...same keys...},
        "roulette":  {...same keys...},
        "slots":     {...same keys...}
      },
      "history": [                           # last 100 rounds, oldest first
        {"game": "slots", "outcome": "win", "net": 50, "balance": 1050}
      ]
    }
  }
}

If the file is missing the casino starts fresh. If the file is unreadable it is renamed
to casino_data.json.bad (so nothing is lost) and a fresh casino is started. Individual
damaged player records are repaired or skipped with a warning. Any issues are printed to the console.
"""

import json
import os
import random
from itertools import combinations

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
DATA_FILE = "casino_data.json"
STARTING_BALANCE = 1000
REFILL_AMOUNT = 500
REFILL_THRESHOLD = 100      # bank only helps players with fewer chips than this
INTEREST_RATE = 0.1         # 10% interest on borrowed chips
MIN_BET = 5
MAX_BET = 1000
MAX_HISTORY = 100
MAX_NAME_LENGTH = 20

GAME_TITLES = {
    "blackjack": "Blackjack",
    "holdem": "Texas Hold'em",
    "roulette": "Roulette",
    "slots": "Slots",
}
GAME_NAMES = list(GAME_TITLES)
OUTCOMES = ("win", "loss", "push")

SUITS = ["S", "H", "D", "C"]  # Spades, Hearts, Diamonds, Clubs (plain letters work in any terminal)
RANK_NAMES = {11: "J", 12: "Q", 13: "K", 14: "A"}


# ---------------------------------------------------------------------------
# Input and output helpers
# ---------------------------------------------------------------------------
def print_header(title):
    """Print a centered title between two rules."""
    print("\n" + "=" * 54)
    print(title.center(54))
    print("=" * 54)


def format_money(amount, show_sign=False):
    """Format chips like $1,250, -$40 or (with show_sign) +$40."""
    if amount < 0:
        sign = "-"
    elif show_sign:
        sign = "+"
    else:
        sign = ""
    return f"{sign}${abs(amount):,}"


def read_int(prompt, minimum, maximum):
    """Keep asking until the user types a whole number from minimum to maximum."""
    while True:
        raw = input(prompt).strip()
        try:
            value = int(raw)
        except ValueError:
            print(f"  '{raw}' is not a whole number. Please try again.")
            continue
        if value < minimum or value > maximum:
            print(f"  Please enter a number from {minimum} to {maximum}.")
        else:
            return value


def read_choice(prompt, valid_choices):
    """Keep asking until the user types one of valid_choices (lowercase strings)."""
    while True:
        choice = input(prompt).strip().lower()
        if choice in valid_choices:
            return choice
        print(f"  Invalid choice. Please enter one of: {', '.join(valid_choices)}")


def read_bet(balance, prompt="Bet"):
    """Ask for a bet. Returns the amount, or None if the player goes back."""
    upper_limit = min(balance, MAX_BET)
    if upper_limit < MIN_BET:
        print(f"  You need at least {format_money(MIN_BET)} to bet. "
              "Visit the bank from the lobby for free chips.")
        return None
    while True:
        raw = input(f"{prompt} ({format_money(MIN_BET)}-{format_money(upper_limit)}, "
                    "or 'b' to go back): $").strip().lower()
        if raw in ("b", "back"):
            return None
        try:
            amount = int(raw.replace(",", "").replace("$", ""))
        except ValueError:
            print(f"  '{raw}' is not a valid amount. Enter whole dollars, e.g. 25.")
            continue
        if amount < MIN_BET:
            print(f"  The minimum bet is {format_money(MIN_BET)}.")
        elif amount > upper_limit:
            print(f"  The most you can bet right now is {format_money(upper_limit)}.")
        else:
            return amount


def outcome_from_net(net):
    """Turn a chip change into 'win', 'loss' or 'push'."""
    if net > 0:
        return "win"
    if net < 0:
        return "loss"
    return "push"


# ---------------------------------------------------------------------------
# Saving and loading
# ---------------------------------------------------------------------------
def new_player_record():
    """Create a fresh player record with starting chips and empty statistics."""
    games = {}
    for game in GAME_NAMES:
        games[game] = {"played": 0, "won": 0, "lost": 0, "pushed": 0, "net": 0}
    return {"balance": STARTING_BALANCE, "games": games, "history": []}


def is_whole_number(value):
    """True for ints (but not booleans, which Python treats as ints)."""
    return isinstance(value, int) and not isinstance(value, bool)


def clean_player_record(record):
    """Validate a record loaded from disk.

    Returns a repaired copy with every field present and of the right type,
    or None if the record is unusable (e.g. no valid balance).
    """
    if not isinstance(record, dict):
        return None
    balance = record.get("balance")
    if not is_whole_number(balance) or balance < 0:
        return None

    cleaned = new_player_record()
    cleaned["balance"] = balance

    saved_games = record.get("games")
    if isinstance(saved_games, dict):
        for game in GAME_NAMES:
            saved_stats = saved_games.get(game)
            if not isinstance(saved_stats, dict):
                continue
            for key in cleaned["games"][game]:
                if is_whole_number(saved_stats.get(key)):
                    cleaned["games"][game][key] = saved_stats[key]

    saved_history = record.get("history")
    if isinstance(saved_history, list):
        for entry in saved_history:
            if (isinstance(entry, dict)
                    and entry.get("game") in GAME_NAMES
                    and entry.get("outcome") in OUTCOMES
                    and is_whole_number(entry.get("net"))
                    and is_whole_number(entry.get("balance"))):
                cleaned["history"].append({
                    "game": entry["game"],
                    "outcome": entry["outcome"],
                    "net": entry["net"],
                    "balance": entry["balance"],
                })
        del cleaned["history"][:-MAX_HISTORY]
    return cleaned


def set_aside_bad_file(path):
    """Rename an unreadable save file so a fresh one does not overwrite it."""
    try:
        os.replace(path, path + ".bad")
        print(f"  The unreadable file was kept as {path}.bad")
    except OSError:
        print("  (The unreadable file could not be backed up.)")


def load_data(path=DATA_FILE):
    """Load all players from the JSON save file. Always returns a usable dict."""
    data = {"players": {}}
    try:
        with open(path, "r", encoding="utf-8") as file:
            raw = json.load(file)
    except FileNotFoundError:
        print("No save file found - starting a fresh casino.")
        return data
    except (ValueError, OSError) as error:  # ValueError covers bad JSON/encoding
        print(f"Could not read {path} ({error}). Starting a fresh casino.")
        set_aside_bad_file(path)
        return data

    players = raw.get("players") if isinstance(raw, dict) else None
    if not isinstance(players, dict):
        print(f"{path} does not have the expected layout. Starting a fresh casino.")
        set_aside_bad_file(path)
        return data

    skipped = 0
    for name, record in players.items():
        cleaned = clean_player_record(record)
        if isinstance(name, str) and is_valid_name(name) and cleaned is not None:
            data["players"][name] = cleaned
        else:
            skipped += 1
    if skipped > 0:
        print(f"Warning: skipped {skipped} unreadable player record(s).")
    print(f"Loaded {len(data['players'])} player(s) from {path}.")
    return data


def save_data(data, path=DATA_FILE):
    """Write all players to disk. Returns True on success."""
    temp_path = path + ".tmp"
    try:
        # Write to a temporary file first so a crash cannot corrupt the real save.
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2)
        os.replace(temp_path, path)
        return True
    except OSError as error:
        print(f"Warning: could not save your progress ({error}).")
        return False


# ---------------------------------------------------------------------------
# Player management (add / find / update / remove)
# ---------------------------------------------------------------------------
def is_valid_name(name):
    """Names are 1-20 characters: letters, digits, spaces, '-' or '_'."""
    if name != name.strip() or not 0 < len(name) <= MAX_NAME_LENGTH:
        return False
    for character in name:
        if not (character.isalnum() or character in " _-"):
            return False
    return True


def find_player_name(data, name):
    """Case-insensitive lookup. Returns the stored name or None."""
    wanted = name.strip().lower()
    for existing in data["players"]:
        if existing.lower() == wanted:
            return existing
    return None


def ask_new_name(data, current_name=None):
    """Ask for a valid, unused player name. Blank input cancels (returns None)."""
    while True:
        name = input(f"Player name (letters, numbers, spaces, - or _; up to "
                     f"{MAX_NAME_LENGTH} characters; blank to cancel): ").strip()
        if name == "":
            return None
        if not is_valid_name(name):
            print("  That name has invalid characters or is too long.")
            continue
        existing = find_player_name(data, name)
        if existing is not None and existing != current_name:
            print(f"  The name '{existing}' is already taken.")
            continue
        return name


def create_player(data):
    """Add a new player. Returns the new name, or None if cancelled."""
    name = ask_new_name(data)
    if name is None:
        return None
    data["players"][name] = new_player_record()
    save_data(data)
    print(f"Welcome, {name}! You start with {format_money(STARTING_BALANCE)} in chips.")
    return name


def rename_player(data, name):
    """Change a player's name. Returns the (possibly unchanged) name."""
    new_name = ask_new_name(data, current_name=name)
    if new_name is None:
        print("Rename cancelled.")
        return name
    data["players"][new_name] = data["players"].pop(name)
    save_data(data)
    print(f"Renamed '{name}' to '{new_name}'.")
    return new_name


def delete_player(data, name):
    """Permanently remove a player after confirmation. Returns True if deleted."""
    print(f"This permanently deletes '{name}' and all of their chips and statistics.")
    answer = input(f"Type the name '{name}' to confirm (or press Enter to cancel): ").strip()
    if answer.lower() != name.lower():
        print("Deletion cancelled.")
        return False
    del data["players"][name]
    save_data(data)
    print(f"Player '{name}' was deleted.")
    return True


def select_player(data, current=None):
    """Let the user pick or create a player.

    At startup current is None and Q quits (returns None). When switching,
    Q cancels and the current player is returned.
    """
    while True:
        names = sorted(data["players"], key=str.lower)
        print_header("PLAYER SELECT")
        if not names:
            print("  No players yet - create one to get started.")
        for number, player_name in enumerate(names, start=1):
            chips = format_money(data["players"][player_name]["balance"])
            print(f"  {number}. {player_name:<{MAX_NAME_LENGTH}} {chips:>12}")
        print("  N. New player")
        print("  Q. " + ("Quit" if current is None else "Cancel"))

        choice = input("Choose a player number, N or Q: ").strip().lower()
        if choice == "q":
            return current
        if choice == "n":
            created = create_player(data)
            if created is not None:
                return created
            continue
        try:
            index = int(choice)
        except ValueError:
            print("  Please enter a player number, N or Q.")
            continue
        if 1 <= index <= len(names):
            return names[index - 1]
        print(f"  Please enter a number from 1 to {len(names)}.")


def manage_profile(data, name):
    """Profile menu. Returns the active player name, or None if the casino should exit."""
    while True:
        print_header(f"PROFILE: {name}")
        print("  1. Switch player")
        print("  2. Rename this player")
        print("  3. Delete this player")
        print("  4. Back to lobby")
        choice = read_choice("Choose an option: ", ["1", "2", "3", "4"])
        if choice == "1":
            return select_player(data, current=name)
        if choice == "2":
            name = rename_player(data, name)
        elif choice == "3":
            if delete_player(data, name):
                return select_player(data)
        else:
            return name


# ---------------------------------------------------------------------------
# Results, statistics, leaderboard, bank
# ---------------------------------------------------------------------------
def apply_result(data, name, game, outcome, net):
    """Add a round's chip change to the balance, update stats/history and save."""
    player = data["players"][name]
    player["balance"] += net
    stats = player["games"][game]
    stats["played"] += 1
    if outcome == "win":
        stats["won"] += 1
    elif outcome == "loss":
        stats["lost"] += 1
    else:
        stats["pushed"] += 1
    stats["net"] += net
    player["history"].append({
        "game": game,
        "outcome": outcome,
        "net": net,
        "balance": player["balance"],
    })
    del player["history"][:-MAX_HISTORY]
    save_data(data)


def format_stats_row(label, stats):
    """One aligned row of the statistics table."""
    if stats["played"] > 0:
        win_rate = 100 * stats["won"] / stats["played"]
    else:
        win_rate = 0.0
    return (f"{label:<16}{stats['played']:>7}{stats['won']:>6}{stats['lost']:>6}"
            f"{stats['pushed']:>6}{win_rate:>7.1f}%{format_money(stats['net'], True):>12}")


def show_stats(data, name):
    """Print a per-game statistics table plus totals."""
    player = data["players"][name]
    print_header(f"STATISTICS: {name}")
    print(f"Chips: {format_money(player['balance'])}\n")
    print(f"{'Game':<16}{'Played':>7}{'Won':>6}{'Lost':>6}{'Push':>6}{'Win %':>8}{'Net':>12}")
    print("-" * 63)
    totals = {"played": 0, "won": 0, "lost": 0, "pushed": 0, "net": 0}
    for game in GAME_NAMES:
        stats = player["games"][game]
        print(format_stats_row(GAME_TITLES[game], stats))
        for key in totals:
            totals[key] += stats[key]
    print("-" * 63)
    print(format_stats_row("TOTAL", totals))


def show_leaderboard(data):
    """Rank all players by chips."""
    print_header("LEADERBOARD")
    ranked = sorted(data["players"].items(),
                    key=lambda item: item[1]["balance"], reverse=True)
    print(f"{'Rank':<6}{'Player':<{MAX_NAME_LENGTH + 2}}{'Chips':>12}{'Rounds':>9}{'Net':>12}")
    print("-" * (6 + MAX_NAME_LENGTH + 2 + 33))
    for rank, (player_name, record) in enumerate(ranked, start=1):
        rounds = 0
        total_net = 0
        for game in GAME_NAMES:
            rounds += record["games"][game]["played"]
            total_net += record["games"][game]["net"]
        print(f"{rank:<6}{player_name:<{MAX_NAME_LENGTH + 2}}"
              f"{format_money(record['balance']):>12}{rounds:>9}"
              f"{format_money(total_net, True):>12}")


def show_history(data, name):
    """Show the player's ten most recent rounds, newest first."""
    history = data["players"][name]["history"]
    print_header(f"RECENT ROUNDS: {name}")
    if not history:
        print("No rounds played yet. Try a game from the lobby!")
        return
    for entry in reversed(history[-10:]):
        print(f"{GAME_TITLES[entry['game']]:<15}{entry['outcome'].upper():<6}"
              f"{format_money(entry['net'], True):>10}   "
              f"chips after: {format_money(entry['balance'])}")


def bank_menu(data, name):
    """Give a free refill to players who are nearly out of chips."""
    player = data["players"][name]
    print_header("THE BANK")
    print(f"Your chips: {format_money(player['balance'])}")
    if player["balance"] >= REFILL_THRESHOLD:
        print(f"Free chips are only available when you hold less than "
              f"{format_money(REFILL_THRESHOLD)}.")
        return
    answer = read_choice(f"You're low on chips! Claim {format_money(REFILL_AMOUNT)} free? (y/n): ",
                         ["y", "n"])
    if answer == "y":
        player["balance"] += REFILL_AMOUNT
        save_data(data)
        print(f"Added {format_money(REFILL_AMOUNT)}. You now have {format_money(player['balance'])}.")
    else:
        print("No problem - maybe next time.")


# ---------------------------------------------------------------------------
# Cards (shared by Blackjack and Hold'em). A card is a (rank, suit) tuple, rank 2-14.
# ---------------------------------------------------------------------------
def build_deck(number_of_decks=1):
    """Return a shuffled list of cards made from one or more 52-card decks."""
    deck = []
    for _ in range(number_of_decks):
        for suit in SUITS:
            for rank in range(2, 15):
                deck.append((rank, suit))
    random.shuffle(deck)
    return deck


def card_text(card):
    """Short text such as 'AS' or '10H'."""
    rank, suit = card
    return f"{RANK_NAMES.get(rank, str(rank))}{suit}"


def cards_text(cards):
    """Space-separated text for a list of cards."""
    return " ".join(card_text(card) for card in cards)


# ---------------------------------------------------------------------------
# Blackjack
# ---------------------------------------------------------------------------
BLACKJACK_DECKS = 4
BLACKJACK_RESHUFFLE_AT = 20  # reshuffle when fewer cards than this remain


def blackjack_value(cards):
    """Best blackjack total: aces count 11 unless that would bust the hand."""
    total = 0
    aces = 0
    for rank, _ in cards:
        if rank == 14:
            aces += 1
            total += 11
        elif rank >= 11:
            total += 10
        else:
            total += rank
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    return total


def is_blackjack(cards):
    """A two-card 21."""
    return len(cards) == 2 and blackjack_value(cards) == 21


def blackjack_player_turn(shoe, player_cards, bet, balance):
    """Let the player hit, stand or double. Returns the final bet."""
    while blackjack_value(player_cards) < 21:
        options = ["h", "s"]
        prompt = "[H]it or [S]tand"
        if len(player_cards) == 2 and balance >= bet * 2:
            options.append("d")
            prompt += " or [D]ouble down"
        choice = read_choice(prompt + ": ", options)
        if choice == "s":
            break
        if choice == "d":
            bet *= 2
            print(f"Doubled! Your bet is now {format_money(bet)} and you get one card.")
        player_cards.append(shoe.pop())
        print(f"You drew {card_text(player_cards[-1])}. "
              f"Hand: {cards_text(player_cards)} (total {blackjack_value(player_cards)})")
        if choice == "d":
            break
    return bet


def blackjack_dealer_turn(shoe, dealer_cards):
    """Dealer reveals and draws until 17 or more. Returns the dealer total."""
    print(f"\nDealer reveals: {cards_text(dealer_cards)} "
          f"(total {blackjack_value(dealer_cards)})")
    while blackjack_value(dealer_cards) < 17:
        dealer_cards.append(shoe.pop())
        print(f"Dealer draws {card_text(dealer_cards[-1])} "
              f"(total {blackjack_value(dealer_cards)})")
    return blackjack_value(dealer_cards)


def blackjack_round(shoe, bet, balance):
    """Play one hand. Returns (outcome, net chip change)."""
    player_cards = [shoe.pop(), shoe.pop()]
    dealer_cards = [shoe.pop(), shoe.pop()]
    print(f"\nDealer shows: {card_text(dealer_cards[0])} ??")
    print(f"Your hand:    {cards_text(player_cards)} (total {blackjack_value(player_cards)})")

    player_has_blackjack = is_blackjack(player_cards)
    dealer_has_blackjack = is_blackjack(dealer_cards)
    if player_has_blackjack or dealer_has_blackjack:
        print(f"Dealer reveals: {cards_text(dealer_cards)}")
        if player_has_blackjack and dealer_has_blackjack:
            print("Both of you have Blackjack - push!")
            return "push", 0
        if player_has_blackjack:
            print("BLACKJACK! Pays 3 to 2.")
            return "win", bet * 3 // 2
        print("Dealer has Blackjack.")
        return "loss", -bet

    bet = blackjack_player_turn(shoe, player_cards, bet, balance)
    player_total = blackjack_value(player_cards)
    if player_total > 21:
        print("Bust! You went over 21.")
        return "loss", -bet

    dealer_total = blackjack_dealer_turn(shoe, dealer_cards)
    if dealer_total > 21:
        print("Dealer busts - you win!")
        return "win", bet
    if player_total > dealer_total:
        print(f"You win, {player_total} to {dealer_total}.")
        return "win", bet
    if player_total < dealer_total:
        print(f"Dealer wins, {dealer_total} to {player_total}.")
        return "loss", -bet
    print(f"Push - you both have {player_total}.")
    return "push", 0


def play_blackjack(data, name):
    """Blackjack session: play hands until the player goes back to the lobby."""
    print_header("BLACKJACK")
    print("Get closer to 21 than the dealer without going over.")
    print("2-10 count face value, J/Q/K count 10, Ace counts 1 or 11.")
    print("Suits: S=Spades H=Hearts D=Diamonds C=Clubs.")
    print("Blackjack pays 3 to 2. Dealer stands on all 17s.")
    print("On your first move you may Double Down: double the bet, take one card.")
    shoe = build_deck(BLACKJACK_DECKS)
    while True:
        balance = data["players"][name]["balance"]
        print(f"\nChips: {format_money(balance)}")
        bet = read_bet(balance)
        if bet is None:
            return
        if len(shoe) < BLACKJACK_RESHUFFLE_AT:
            print("Dealer shuffles a fresh shoe...")
            shoe = build_deck(BLACKJACK_DECKS)
        outcome, net = blackjack_round(shoe, bet, balance)
        apply_result(data, name, "blackjack", outcome, net)
        print(f"Result: {outcome.upper()} ({format_money(net, True)}). "
              f"Chips: {format_money(data['players'][name]['balance'])}")


# ---------------------------------------------------------------------------
# Texas Hold'em (you vs. computer opponents, fixed-limit betting)
# ---------------------------------------------------------------------------
HOLDEM_MAX_RAISES = 3
HOLDEM_BOT_NAMES = ["Rita", "Max", "Dana", "Leo", "Sam"]
HAND_NAMES = ["High Card", "One Pair", "Two Pair", "Three of a Kind", "Straight",
              "Flush", "Full House", "Four of a Kind", "Straight Flush"]
# How strong a bot considers a made hand of each category (index = hand category).
CATEGORY_STRENGTH = [0.2, 0.45, 0.65, 0.75, 0.85, 0.9, 0.95, 1.0, 1.0]


def evaluate_five(cards):
    """Score exactly five cards. Higher tuples beat lower tuples.

    The first number is the hand category (0 high card ... 8 straight flush); the
    rest are tie-breakers in order of importance, so tuples compare correctly.
    """
    ranks = sorted((rank for rank, _ in cards), reverse=True)
    counts = {}
    for rank in ranks:
        counts[rank] = counts.get(rank, 0) + 1
    # Group by how many times a rank appears, then by rank: e.g. a full house
    # 9-9-9-4-4 becomes [(9, 3), (4, 2)].
    groups = sorted(counts.items(), key=lambda item: (item[1], item[0]), reverse=True)
    ordered_ranks = [rank for rank, _ in groups]
    pattern = [count for _, count in groups]

    is_flush = len({suit for _, suit in cards}) == 1
    straight_high = 0
    unique_ranks = sorted(counts, reverse=True)
    if len(unique_ranks) == 5:
        if unique_ranks[0] - unique_ranks[4] == 4:
            straight_high = unique_ranks[0]
        elif unique_ranks == [14, 5, 4, 3, 2]:  # the "wheel": A-2-3-4-5
            straight_high = 5

    if straight_high and is_flush:
        return (8, straight_high)
    if pattern == [4, 1]:
        return (7, *ordered_ranks)
    if pattern == [3, 2]:
        return (6, *ordered_ranks)
    if is_flush:
        return (5, *ranks)
    if straight_high:
        return (4, straight_high)
    if pattern == [3, 1, 1]:
        return (3, *ordered_ranks)
    if pattern == [2, 2, 1]:
        return (2, *ordered_ranks)
    if pattern == [2, 1, 1, 1]:
        return (1, *ordered_ranks)
    return (0, *ranks)


def best_hand(cards):
    """Best five-card score from five, six or seven cards."""
    return max(evaluate_five(list(combo)) for combo in combinations(cards, 5))


def hand_name(score):
    """Human-readable name for a score from evaluate_five/best_hand."""
    if score[0] == 8 and score[1] == 14:
        return "Royal Flush"
    return HAND_NAMES[score[0]]


def estimate_strength(hole_cards, board):
    """Rough 0-1 rating of a bot's hand, used to choose its actions."""
    if len(board) == 0:
        ranks = sorted((rank for rank, _ in hole_cards), reverse=True)
        score = (ranks[0] + ranks[1]) / 40
        if ranks[0] == ranks[1]:
            score += 0.25
        if hole_cards[0][1] == hole_cards[1][1]:
            score += 0.05
        if ranks[0] != ranks[1] and ranks[0] - ranks[1] <= 2:
            score += 0.05
        return min(score, 1.0)
    return CATEGORY_STRENGTH[best_hand(hole_cards + board)[0]]


def bot_action(seat, board, owed, can_raise):
    """Decide 'fold', 'call' (or check) or 'raise' for a computer opponent."""
    strength = estimate_strength(seat["hole"], board)
    roll = random.random()  # a little randomness makes bluffs and slow-plays possible
    if strength >= 0.75 and can_raise and roll < 0.7:
        return "raise"
    if owed == 0:
        if strength >= 0.55 and can_raise and roll < 0.35:
            return "raise"
        return "call"
    if strength >= 0.4 or roll < 0.15:
        return "call"
    return "fold"


def create_holdem_seats(opponent_count, balance):
    """Seat the human (always seat 0) and the computer opponents."""
    seats = [{"name": "You", "is_human": True, "hole": [], "active": True,
              "contributed": 0, "round_bet": 0, "stack": balance}]
    for bot_name in random.sample(HOLDEM_BOT_NAMES, opponent_count):
        # Computer players are funded by the house, so they never run out (stack None).
        seats.append({"name": bot_name, "is_human": False, "hole": [], "active": True,
                      "contributed": 0, "round_bet": 0, "stack": None})
    return seats


def pot_size(seats):
    """Total chips every seat has put in this hand."""
    return sum(seat["contributed"] for seat in seats)


def count_active(seats):
    """Number of players who have not folded."""
    return sum(1 for seat in seats if seat["active"])


def pay_chips(seat, amount):
    """Move chips from a seat into the pot."""
    seat["contributed"] += amount
    seat["round_bet"] += amount
    if seat["is_human"]:
        seat["stack"] -= amount


def describe_action(seat, action, owed, unit):
    """Sentence announcing what a seat just did."""
    subject = "You" if seat["is_human"] else seat["name"]
    s = "" if seat["is_human"] else "s"  # "You fold" but "Rita folds"
    if action == "fold":
        return f"{subject} fold{s}."
    if action == "call":
        if owed == 0:
            return f"{subject} check{s}."
        return f"{subject} call{s} {format_money(owed)}."
    if owed == 0:
        return f"{subject} bet{s} {format_money(unit)}."
    return f"{subject} raise{s} by {format_money(unit)}."


def holdem_human_action(seat, owed, unit, can_raise, pot):
    """Ask the player what to do. Returns 'fold', 'call' or 'raise'."""
    if owed > seat["stack"]:
        print(f"You can't afford to call {format_money(owed)} - you must fold.")
        return "fold"
    options = ["f", "c"]
    labels = ["[F]old", "[C]heck" if owed == 0 else f"[C]all {format_money(owed)}"]
    if can_raise and owed + unit <= seat["stack"]:
        options.append("r")
        labels.append(("[R]aise " if owed > 0 else "[R] Bet ") + format_money(unit))
    print(f"Pot: {format_money(pot)} | To call: {format_money(owed)} | "
          f"Your chips: {format_money(seat['stack'])}")
    choice = read_choice(", ".join(labels) + ": ", options)
    return {"f": "fold", "c": "call", "r": "raise"}[choice]


def holdem_betting_round(seats, board, unit):
    """Run one betting round. Fixed bet size, at most HOLDEM_MAX_RAISES raises."""
    for seat in seats:
        seat["round_bet"] = 0
    current_bet = 0
    raises = 0
    pending = [seat for seat in seats if seat["active"]]  # players who still need to act
    while pending and seats[0]["active"]:
        seat = pending.pop(0)
        if not seat["active"]:
            continue
        if count_active(seats) == 1:
            break
        owed = current_bet - seat["round_bet"]
        can_raise = raises < HOLDEM_MAX_RAISES
        if seat["is_human"]:
            action = holdem_human_action(seat, owed, unit, can_raise, pot_size(seats))
        else:
            action = bot_action(seat, board, owed, can_raise)

        print("  " + describe_action(seat, action, owed, unit))
        if action == "fold":
            seat["active"] = False
        elif action == "call":
            pay_chips(seat, owed)
        else:
            pay_chips(seat, owed + unit)
            current_bet += unit
            raises += 1
            # Everyone else still in the hand must respond to the raise.
            start = seats.index(seat)
            after_raiser = seats[start + 1:] + seats[:start]
            pending = [other for other in after_raiser if other["active"]]


def show_holdem_table(seats, board, stage_name):
    """Print the current state of the hand."""
    print(f"\n--- {stage_name} ---")
    print(f"Board:      {cards_text(board) if board else '(no community cards yet)'}")
    print(f"Your hand:  {cards_text(seats[0]['hole'])}")
    if board:
        print(f"Best so far: {hand_name(best_hand(seats[0]['hole'] + board))}")
    statuses = []
    for seat in seats[1:]:
        statuses.append(f"{seat['name']} ({'in' if seat['active'] else 'folded'})")
    print(f"Opponents:  {', '.join(statuses)}")
    print(f"Pot:        {format_money(pot_size(seats))}")


def holdem_showdown(seats, board):
    """Reveal all remaining hands. Returns the list of winning seats (ties allowed)."""
    print("\n--- SHOWDOWN ---")
    print(f"Board: {cards_text(board)}")
    contenders = []
    for seat in seats:
        if seat["active"]:
            score = best_hand(seat["hole"] + board)
            contenders.append((seat, score))
            print(f"  {seat['name']:<6} {cards_text(seat['hole']):<8} -> {hand_name(score)}")
    best_score = max(score for _, score in contenders)
    return [seat for seat, score in contenders if score == best_score]


def holdem_hand(balance, opponent_count, unit):
    """Play one full hand. Returns (outcome, net chip change for the player)."""
    deck = build_deck(1)
    seats = create_holdem_seats(opponent_count, balance)
    for seat in seats:
        seat["hole"] = [deck.pop(), deck.pop()]
        pay_chips(seat, unit)  # everyone antes one unit

    board = []
    for stage_name, new_cards in [("PRE-FLOP", 0), ("FLOP", 3), ("TURN", 1), ("RIVER", 1)]:
        for _ in range(new_cards):
            board.append(deck.pop())
        show_holdem_table(seats, board, stage_name)
        holdem_betting_round(seats, board, unit)
        if not seats[0]["active"] or count_active(seats) == 1:
            break

    human = seats[0]
    if not human["active"]:
        print(f"\nYou folded and lose your {format_money(human['contributed'])}.")
        return "loss", -human["contributed"]

    if count_active(seats) == 1:
        print("\nEveryone else folded!")
        winners = [human]
    else:
        winners = holdem_showdown(seats, board)

    # Split the pot evenly; any odd chips go to the first winner.
    pot = pot_size(seats)
    share, remainder = divmod(pot, len(winners))
    human_winnings = 0
    for index, winner in enumerate(winners):
        if winner["is_human"]:
            human_winnings = share + (remainder if index == 0 else 0)
    winner_names = " and ".join(winner["name"] for winner in winners)
    # "Rita wins" but "You win" / "You and Rita win"
    verb = "wins" if len(winners) == 1 and not winners[0]["is_human"] else "win"
    print(f"\n{winner_names} {verb} the {format_money(pot)} pot"
          f"{' (split)' if len(winners) > 1 else ''}.")
    net = human_winnings - human["contributed"]
    return outcome_from_net(net), net


def play_holdem(data, name):
    """Hold'em session: play hands against computer opponents."""
    print_header("TEXAS HOLD'EM")
    print("You and the computer players each get two private cards. Five shared")
    print("cards come out (flop, turn, river). Make the best five-card hand from")
    print("your two cards plus the board. Suits: S H D C.")
    print("Everyone antes one 'unit'. Each betting round a bet or raise is one unit,")
    print(f"with at most {HOLDEM_MAX_RAISES} raises per round. If you cannot afford a bet you must fold.")
    print("Hand ranks (low to high): " + ", ".join(HAND_NAMES) + ".")
    opponent_count = read_int("How many computer opponents? (1-3): ", 1, 3)
    while True:
        balance = data["players"][name]["balance"]
        print(f"\nChips: {format_money(balance)}")
        unit = read_bet(balance, "Ante / bet unit")
        if unit is None:
            return
        outcome, net = holdem_hand(balance, opponent_count, unit)
        apply_result(data, name, "holdem", outcome, net)
        print(f"Result: {outcome.upper()} ({format_money(net, True)}). "
              f"Chips: {format_money(data['players'][name]['balance'])}")


# ---------------------------------------------------------------------------
# Roulette (European wheel: numbers 0-36, single zero)
# ---------------------------------------------------------------------------
RED_NUMBERS = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
ROULETTE_PAYOUTS = {"number": 35, "red": 1, "black": 1, "odd": 1, "even": 1,
                    "low": 1, "high": 1, "dozen": 2, "column": 2}


def roulette_color(number):
    """Pocket colour: 0 is green."""
    if number == 0:
        return "Green"
    return "Red" if number in RED_NUMBERS else "Black"


def roulette_bet_wins(kind, target, number):
    """True if a bet of this kind (and target, where needed) wins on number."""
    if kind == "number":
        return number == target
    if number == 0:  # zero loses every outside bet
        return False
    if kind == "red":
        return number in RED_NUMBERS
    if kind == "black":
        return number not in RED_NUMBERS
    if kind == "odd":
        return number % 2 == 1
    if kind == "even":
        return number % 2 == 0
    if kind == "low":
        return number <= 18
    if kind == "high":
        return number >= 19
    if kind == "dozen":
        return (number - 1) // 12 + 1 == target
    return (number - 1) % 3 + 1 == target  # column


def ask_roulette_bet(choice, chips_left):
    """Ask what to bet on and how much. Returns a bet dict, or None if cancelled."""
    target = None
    if choice == "1":
        kind = "number"
        target = read_int("Which number (0-36)? ", 0, 36)
        label = f"Number {target}"
    elif choice == "2":
        kind = "red" if read_choice("Red or black? (r/b): ", ["r", "b"]) == "r" else "black"
        label = kind.capitalize()
    elif choice == "3":
        kind = "odd" if read_choice("Odd or even? (o/e): ", ["o", "e"]) == "o" else "even"
        label = kind.capitalize()
    elif choice == "4":
        kind = "low" if read_choice("Low 1-18 or high 19-36? (l/h): ", ["l", "h"]) == "l" else "high"
        label = "Low (1-18)" if kind == "low" else "High (19-36)"
    elif choice == "5":
        kind = "dozen"
        target = read_int("Which dozen? 1 (1-12), 2 (13-24), 3 (25-36): ", 1, 3)
        label = f"Dozen {target}"
    else:
        kind = "column"
        target = read_int("Which column? 1 (1,4,7..34), 2 (2,5,8..35), 3 (3,6,9..36): ", 1, 3)
        label = f"Column {target}"
    amount = read_bet(chips_left, f"Amount on {label}")
    if amount is None:
        return None
    return {"kind": kind, "target": target, "label": label, "amount": amount}


def show_roulette_slip(bets, chips_left):
    """Print the bets placed so far for this spin."""
    print("\nYour bets this spin:")
    if not bets:
        print("  (none yet)")
    for number, bet in enumerate(bets, start=1):
        payout = ROULETTE_PAYOUTS[bet["kind"]]
        print(f"  {number}. {bet['label']:<14} {format_money(bet['amount']):>8}  pays {payout}:1")
    print(f"Chips not yet bet: {format_money(chips_left)}")
    print("Keys: 1-6 add bet | R repeat last | C clear | S spin | B leave table")


def spin_roulette(bets):
    """Spin the wheel and settle every bet. Returns (outcome, net chip change)."""
    number = random.randint(0, 36)
    print(f"\nThe wheel spins... the ball lands on {number} ({roulette_color(number)})!")
    net = 0
    for bet in bets:
        if roulette_bet_wins(bet["kind"], bet["target"], number):
            winnings = bet["amount"] * ROULETTE_PAYOUTS[bet["kind"]]
            net += winnings
            print(f"  WIN   {bet['label']:<14} {format_money(winnings, True):>10}")
        else:
            net -= bet["amount"]
            print(f"  LOSE  {bet['label']:<14} {format_money(-bet['amount']):>10}")
    print(f"Spin total: {format_money(net, True)}")
    return outcome_from_net(net), net


def play_roulette(data, name):
    """Roulette session: place several bets, spin, repeat."""
    print_header("ROULETTE")
    print("Place as many bets as you like, then spin. The wheel has 0-36.")
    print("  1) Single number           pays 35:1")
    print("  2) Red / Black             pays  1:1")
    print("  3) Odd / Even              pays  1:1")
    print("  4) Low 1-18 / High 19-36   pays  1:1")
    print("  5) Dozen (1-12/13-24/25-36) pays 2:1")
    print("  6) Column (3 columns of the table) pays 2:1")
    print("Zero loses every bet except a bet on 0 itself.")
    last_bets = []
    while True:
        balance = data["players"][name]["balance"]
        if balance < MIN_BET:
            print(f"\nYou need at least {format_money(MIN_BET)} to play. Visit the bank in the lobby.")
            return
        bets = []
        spinning = False
        while not spinning:
            chips_left = balance - sum(bet["amount"] for bet in bets)
            show_roulette_slip(bets, chips_left)
            choice = read_choice("Roulette> ", ["1", "2", "3", "4", "5", "6", "r", "c", "s", "b"])
            if choice in ("1", "2", "3", "4", "5", "6"):
                if chips_left < MIN_BET:
                    print(f"  Not enough chips left for another bet (minimum {format_money(MIN_BET)}).")
                    continue
                bet = ask_roulette_bet(choice, chips_left)
                if bet is not None:
                    bets.append(bet)
            elif choice == "r":
                if not last_bets:
                    print("  No previous bets to repeat.")
                elif sum(bet["amount"] for bet in last_bets) > balance:
                    print("  You can't afford to repeat those bets.")
                else:
                    bets = [dict(bet) for bet in last_bets]
            elif choice == "c":
                bets = []
            elif choice == "s":
                if bets:
                    spinning = True
                else:
                    print("  Place at least one bet before spinning.")
            else:
                return
        outcome, net = spin_roulette(bets)
        last_bets = bets
        apply_result(data, name, "roulette", outcome, net)
        print(f"Chips: {format_money(data['players'][name]['balance'])}")


# ---------------------------------------------------------------------------
# Slots
# ---------------------------------------------------------------------------
# Each reel is a "strip" of 30 symbols; more copies of a symbol means it shows up more often.
SLOT_REEL = (["Cherry"] * 8 + ["Lemon"] * 7 + ["Orange"] * 6
             + ["Bell"] * 4 + ["Bar"] * 3 + ["Seven"] * 2)
SLOT_PAYOUTS = {"Cherry": 5, "Lemon": 8, "Orange": 12, "Bell": 25, "Bar": 50, "Seven": 100}
SLOT_TWO_CHERRY_PAYOUT = 2


def slot_multiplier(reels):
    """Payout multiplier (profit per chip bet) for three reel symbols, 0 for no win."""
    if reels[0] == reels[1] == reels[2]:
        return SLOT_PAYOUTS[reels[0]]
    if reels.count("Cherry") == 2:
        return SLOT_TWO_CHERRY_PAYOUT
    return 0


def play_slots(data, name):
    """Slots session: spin the reels until the player goes back."""
    print_header("SLOT MACHINE")
    print("Three reels spin. Match symbols to win (payout is profit per chip bet):")
    for symbol, multiplier in SLOT_PAYOUTS.items():
        print(f"  3 x {symbol:<7} pays {multiplier}:1")
    print(f"  Exactly 2 Cherries pays {SLOT_TWO_CHERRY_PAYOUT}:1")
    while True:
        balance = data["players"][name]["balance"]
        print(f"\nChips: {format_money(balance)}")
        bet = read_bet(balance)
        if bet is None:
            return
        reels = [random.choice(SLOT_REEL) for _ in range(3)]
        print("\n[ " + " | ".join(f"{symbol:^7}" for symbol in reels) + " ]")
        multiplier = slot_multiplier(reels)
        if multiplier > 0:
            net = bet * multiplier
            print(f"WINNER! Pays {multiplier}:1")
        else:
            net = -bet
            print("No win this time.")
        apply_result(data, name, "slots", outcome_from_net(net), net)
        print(f"Result: {format_money(net, True)}. "
              f"Chips: {format_money(data['players'][name]['balance'])}")


# ---------------------------------------------------------------------------
# Lobby / main program
# ---------------------------------------------------------------------------
GAME_ACTIONS = {
    "1": play_blackjack,
    "2": play_holdem,
    "3": play_roulette,
    "4": play_slots,
}


def show_lobby(name, balance):
    """Print the main menu."""
    print_header("CASINO LOBBY")
    print(f"Player: {name}     Chips: {format_money(balance)}")
    print("-" * 54)
    print("  1. Blackjack")
    print("  2. Texas Hold'em")
    print("  3. Roulette")
    print("  4. Slots")
    print("  5. My statistics")
    print("  6. Leaderboard")
    print("  7. Recent rounds")
    print("  8. The bank (free chips when low)")
    print("  9. Player profile (switch / rename / delete)")
    print("  0. Save and exit")


def run_lobby(data, name):
    """Main menu loop. Runs until the player exits or no player remains."""
    while name is not None:
        show_lobby(name, data["players"][name]["balance"])
        choice = read_choice("Choose an option (0-9): ", list("0123456789"))
        if choice in GAME_ACTIONS:
            GAME_ACTIONS[choice](data, name)
        elif choice == "5":
            show_stats(data, name)
        elif choice == "6":
            show_leaderboard(data)
        elif choice == "7":
            show_history(data, name)
        elif choice == "8":
            bank_menu(data, name)
        elif choice == "9":
            name = manage_profile(data, name)
        else:
            return


def main():
    """Load the save file, pick a player, run the lobby, then save."""
    print_header("WELCOME TO THE PYTHON CASINO")
    print("Play Blackjack, Texas Hold'em, Roulette and Slots with play-money chips.")
    print(f"Bets run from {format_money(MIN_BET)} to {format_money(MAX_BET)}. "
          "Progress is saved automatically.")
    data = load_data()
    try:
        name = select_player(data)
        if name is not None:
            run_lobby(data, name)
    except (KeyboardInterrupt, EOFError):
        # A round in progress is never half-applied: chips only change when a round ends.
        print("\nInput ended - leaving the casino.")
    save_data(data)
    print("\nThanks for playing. Your progress has been saved. Goodbye!")


if __name__ == "__main__":
    main()
