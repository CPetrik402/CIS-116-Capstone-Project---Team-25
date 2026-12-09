# Python Casino

A text-based casino with four games, player profiles and automatic saving.

    python casino.py

## What you can do

| Lobby option | What it does |
|---|---|
| 1. Blackjack | Hit, stand or double down against a dealer (4-deck shoe, blackjack pays 3:2) |
| 2. Texas Hold'em | Fixed-limit hold'em against 1-3 computer opponents with pre-flop, flop, turn and river betting |
| 3. Roulette | European wheel (0-36). Place several bets per spin: number, red/black, odd/even, low/high, dozen, column |
| 4. Slots | Three reels with a paytable |
| 5. My statistics | Played / won / lost / push / win % / net chips for each game |
| 6. Leaderboard | All saved players ranked by chips |
| 7. Recent rounds | Your last ten rounds |
| 8. The bank | Free chips when you hold fewer than $100 |
| 9. Player profile | Switch player, rename, or delete a player |
| 0. Save and exit | Saves and quits |


## Save file: `casino_data.json`

Created in the folder you run the program from (relative path) and rewritten after every round.

    {
      "players": {
        "<player name>": {
          "balance": 1000,
          "games": {
            "blackjack": {"played": 0, "won": 0, "lost": 0, "pushed": 0, "net": 0},
            "holdem":    {"played": 0, "won": 0, "lost": 0, "pushed": 0, "net": 0},
            "roulette":  {"played": 0, "won": 0, "lost": 0, "pushed": 0, "net": 0},
            "slots":     {"played": 0, "won": 0, "lost": 0, "pushed": 0, "net": 0}
          },
          "history": [
            {"game": "slots", "outcome": "win", "net": 50, "balance": 1050}
          ]
        }
      }
    }

- `balance` is the player's chips (whole number, never negative).
- `games` holds running totals per game; `net` is total chips won minus lost.
- `history` keeps the last 100 rounds, oldest first.

If the file is missing, a fresh casino starts. If it cannot be parsed, it is renamed
`casino_data.json.bad` (nothing is lost) and a fresh casino starts. Damaged individual
player records are repaired where possible or skipped with a warning.
Delete `casino_data.json` to reset everything.
