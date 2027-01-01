# signal-bot

Paper trading only. `bot.py` watches Solana coins chosen while under 1 hour old and sends a Telegram
alert when an AI-picked one falls 70% from its high. Settings are in `dip.py`. `backtest.py` replays
the rules on past candles (Actions tab, "backtest"). See `RESEARCH.md`.
