# AI Limits Left

An iPhone widget that shows how much is left of your Claude, ChatGPT, Gemini and Grok plans, and when each limit resets. You can add a second account, or any other AI tool.

![The widget in three sizes, and the pace page of the large one, with made-up numbers](docs/preview.png)

- Percent left of the 5-hour and the weekly limit
- The date and time of each reset
- A refresh button that asks your computer for new numbers, usually within 10 seconds, or up to 17 with Grok (in every size but small)
- Banked usage resets (the ticket), for ChatGPT only: Codex is the only one of these tools whose report includes them
- Pace, in the large and extra large sizes: will the week's limit last the week?

## How it works

A small Python script on your computer asks the AI tools that you are already signed in to how much is left. It sends the percentages to a random address on [ntfy.sh](https://ntfy.sh) every 10 minutes, and when you tap refresh. The widget reads them there.

The script never opens your login files and never sends a login. It needs no other Python packages, and it asks no model, so checking uses none of your limits.

## What you need

- A computer with Python 3.9 or later that is on for part of the day. I run this on Windows 11. The macOS and Linux parts are there but **not tested yet**. They need `curl`, which Windows and macOS have.
- An iPhone or iPad with iOS 26.4 or later and the newest Claude app. The widget runs inside Claude's own "Widgets".
- At least one of these, installed and signed in:

| Service | Tool | Sign in with |
|---|---|---|
| Claude | Claude Code | `claude auth login` |
| ChatGPT | Codex CLI | `codex login` |
| Gemini | Antigravity CLI 1.5.22 or later | `agy login` |
| Grok | Grok Build CLI 2 or later | `grok login` |

Services that you don't have are left out.

**Grok Bot:** the Grok number is your plan's weekly limit as Grok Build reports it. On The X Subscription, Grok Bot shares that limit. On an older SuperGrok or Cursor plan, Grok Bot can have a limit of its own that is not shown. To check, compare it with Settings > Usage & billing in Grok Bot. Grok's tool takes about 10 seconds to answer, so after a tap on refresh the other numbers are sent first.

## Set it up

On Windows, type `py` in place of `python` if `python` is not found.

1. Download this repository (Code > Download ZIP) and unpack it, or clone it.
2. In that folder, see what it reads. This sends nothing:
   ```
   python ai_limits.py
   ```
3. Start it. It then also starts by itself when you sign in to your computer:
   ```
   python ai_limits.py install
   ```
   This writes **your own** `widget.js` and `widget.json`, and prints the folder they are in.
4. Open a new chat in [Claude](https://claude.ai), attach those two files, and send this:
   > Make an iPhone Home Screen widget from the attached widget.js and widget.json. Keep the code as it is.
5. Open that chat in the Claude app on your iPhone and allow the widget to use ntfy.sh. Then add "Widgets" from Claude to your Home Screen and choose AI Limits Left.

## Add other AI accounts and tools

**A second account of Claude or ChatGPT.** Both tools can keep another sign-in in a folder of its own. Sign in there first, then add it under a name of up to 12 characters. In PowerShell:

```powershell
mkdir "$HOME\.codex-work"
$env:CODEX_HOME = "$HOME\.codex-work"
codex login
python ai_limits.py add "GPT work" --type codex --env "CODEX_HOME=$HOME\.codex-work"
```

Then close that window, so that Codex goes back to your usual account. For Claude, use `CLAUDE_CONFIG_DIR`, `claude auth login` and `--type claude` in the same way.

**Any other AI tool.** Add a command that prints its limits as JSON:

```
python ai_limits.py add "My AI" --command python /full/path/to/my_ai.py
```

```json
{"windows": [{"minutes": 300, "left": 70, "reset": "2027-01-01T18:00:00Z"},
             {"minutes": 10080, "used": 45, "reset": 1798761600}],
 "banked": 1}
```

`minutes` is the length of the limit: 300 is 5 hours, 10080 is a week, 43200 is 30 days. Give `left` or `used` as a percentage. `reset` and `banked` are optional. Start from [examples/my_ai.py](examples/my_ai.py). This only works if the tool has some way to report your usage. If you get one working, a pull request is welcome.

New services show up on the widget by themselves, 12 at most. Small shows three on a page, medium four, large eight and extra large twelve. Services that are signed out come last. In small, tap the widget for the rest. In the other sizes an arrow button turns the page.

In large, pace has its own page after the services. In extra large it does too once you have more than three services.

```
python ai_limits.py list
python ai_limits.py remove "My AI"
python ai_limits.py remove gemini
python ai_limits.py add gemini
```

## Privacy

- Your ntfy.sh address has no password. It is long and random, so nobody can guess it, but **anyone who has it can read or replace your percentages**. Don't share your own copy of `widget.js`, or `config.json`.
- What is sent: the names of your services, percentages, the length of each limit, reset times, the number of banked resets, and "signed out" or the like if a tool can't be read. No login, email address or chat.
- The refresh button can only ask for a new reading. The script ignores any other message.
- A command that you add runs on your computer as you. Only add ones that you trust.

## If something is wrong

- **Nothing updates:** look at `last.log` in the folder `.ai-limits` of your home folder. The last line should say "Sent to the widget."
- **Refresh turns into a crossed-out cloud:** your computer did not answer. It is off, asleep or not signed in.
- **"Signed out":** run that tool's sign-in command again.
- **Old numbers:** iOS decides when a widget refreshes by itself, so count on 15 to 60 minutes, or tap refresh.
- **"ntfy.sh is limiting this network":** its free service has a daily limit for each network. Wait, and tap refresh less often.
- **Stop and remove everything:** `python ai_limits.py uninstall`

These tools can change what they report at any time, and then a reading can fail until the script is updated.

## Tests

```
python -m unittest discover tests
```

Made with Claude Code. This is an unofficial project, not affiliated with Anthropic, OpenAI, Google, xAI or ntfy. The icons in the preview are from [Phosphor](https://phosphoricons.com) (MIT). [MIT license](LICENSE).
