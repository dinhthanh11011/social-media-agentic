# Social Media Agentic

Makes short science videos for a channel, posts them, answers comments, and learns from the numbers. It runs on one Mac:

- an engine (Python, in the background)
- a Studio app (SwiftUI)
- a video kit (Rust)

The first channel is "Why?" (English).

## Set up a new Mac

1. Install Homebrew (https://brew.sh). Then install Claude Code and sign in: the engine writes scripts through the `claude` CLI.
2. Clone this repo and run:
   ```bash
   make bootstrap     # Xcode tools, uv, ffmpeg, Rust, engine packages; prints a table of what is ready
   make test          # engine tests + Studio tests
   ```
3. Keys: copy the `keys/` folder from the old Mac. On the old Mac, run `cd engine && uv run sma keys export` first. Send the folder through AirDrop or a USB drive (see [keys/README.md](keys/README.md)). Without it, add keys later in Studio under Settings → API keys.
4. Start the engine at login, then open Studio:
   ```bash
   scripts/launchagent.sh install    # runs the engine in the background now and at every login
   make studio                       # builds build/Studio.app and opens it
   ```
5. In Studio, go to Settings → Accounts and sign in to each YouTube channel and TikTok account again. Logins are not carried over.
6. Optional, for voices that run on this Mac (about 5 GB): `scripts/install-voices.sh en` (or `vi`, or both). Without them, the free online voices are used.

The first video needs a Rust build of the kit: about 6 minutes once, then about 20 seconds.

## Where things are

| | |
|---|---|
| Data, database, videos | `~/Library/Application Support/SocialAgentic/` |
| Engine log | `~/Library/Logs/SocialAgentic/engine.log` |
| Engine status / restart | `scripts/launchagent.sh status` · `scripts/launchagent.sh restart` |
| Plans and progress | [docs/superpowers/plans/roadmap.md](docs/superpowers/plans/roadmap.md) |

## Settings that matter most (Studio → Settings)

- **Schedule**:
  - videos per period and period length
  - posting windows
  - "Make videos automatically" (on)
  - "Buffer (days)" (2)
- **Publishing**: Review (default). Every video waits for your approval in Review. Nobody reviews it within 24 h → it is skipped, and new videos pause until you start one by hand.
- **Budget**: monthly cap and cap per video. A video costs about $2–3 with the drawn pictures, so 1 video a day needs a monthly cap of about $90.
- **Video → Characters**: `recurring` shows the channel's mascot beside the captions.
- **Notifications**: macOS, and Telegram (bot token under API keys, chat id here).

Everything is free except the Claude usage, which goes through your Claude Code plan or an API key.
