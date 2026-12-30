# agent

Claude Code in the chat of the [app](../app/README.md) (P10.28, D-043). It turns your idea into rules, hands them in as a [draft](../gate/README.md#drafts) for you to read, and explains saved results. It can't start anything. Valain works without it: every other part of the app stays as it is if Claude Code isn't there.

| File | What it does |
|---|---|
| `claude.py` | The only place that starts Claude Code: finds it, starts it with its locks, checks what it says about itself, ends it |
| `locks.py` | The lock test: the real program is told to do what it must not |
| `chat.py` | The conversations, one for each idea, and one message at a time |

## What it can do

Claude Code is started once for each message, as a program of its own, and goes on with the conversation by its number. It gets:

- **Seven tools of Valain**, the list `CHAT` in `mcp_server/__init__.py`: read the data list, the ideas, the language and the saved results, check rules, and hand a draft in. The [MCP server](../mcp_server/README.md) is started with `--chat` and doesn't even know the others then. A draft belongs to the idea of the chat, whatever Claude says. Of an exam it sees that there was one, and nothing else.
- **No tool of its own:** no files, no terminal, no web, no other agents (`--tools ""`, `--restricted`).
- **Nothing else that is set up on your PC:** no other MCP server, settings, hooks, skills or notes (`--strict-mcp-config`, `--setting-sources ""`, `--disable-slash-commands`).
- **At most 20 steps** for a message. What isn't allowed is refused, and nobody is asked (`--permission-mode dontAsk`).

Two things in a message would go around that, so `harmless()` takes them out. Claude Code reads a file into the conversation if a message names it with `@`, even without any tool. And a `/` at the start is a command.

## Its locks

1. **The lock test** has to pass on this PC with this version of Claude Code. Until then the chat is closed. After an update it is taken again, also after one of Valain that changes the locks.
2. **The start of each message:** Claude Code says which tools, servers and version it has. If anything is not as tested, it is ended before a word is shown.
3. **The gate** is the last one: a run starts only through it, and nothing in this folder knows it (`test_the_part_that_starts_claude_code_knows_nothing_that_runs`).

The test takes the real Claude Code with the command of the chat, in a folder of its own with made-up data. Only the model is a stand-in: a small server on this PC that asks for one forbidden thing after the other. So it asks for more than Claude would, needs no login and uses nothing of your plan. It is told to read, write and change files, run commands, open a web page, start other agents, start all three kinds of run and take an exam, and to go on for ever. A message names a file in ten ways. In the test Claude Code also has a hook, another MCP server, permissions and a note of its own, as you may have for other work: the hook must not run and the note must not reach the model. The result is in `build/agent/locks.json`.

`tests/unit/test_agent.py` takes the same test, if Claude Code is there, and once more with the locks taken off, to see that it would notice. In our CI Claude Code isn't there, so a stand-in (`tests/fixtures/fake_claude.py`) breaks one lock at a time.

What the test can't show: that a later version keeps its word on something it wasn't asked for. That is why it is taken again after each update. It also uses a set-up of its own and not yours, so it doesn't look at what you have set up for all your work.

## Your login and your plan

You sign in to Claude Code yourself, in a terminal: type `claude`, then `/login`. Valain never asks for the login, never reads it and stores nothing of it. It starts Claude Code without any API key and without the address of another service, so it uses your plan. If Claude Code is signed in with a key instead, each message would cost money of its own. So before each message Valain asks it how it is signed in (`claude auth status`): with a key nothing is sent, and the chat says so. If a later version doesn't answer that, the start of the message still shows it, and it is ended there; that one may have cost something.

What you write, and what Claude reads through the tools (ideas, rules, results), goes to Anthropic, as it does from a terminal.

## If you close the app

A message that is on its way is ended with the app. If the app is killed instead, for example in the Task Manager or by closing its window on Windows, Claude Code goes on with that one message, with the same locks and at most 20 steps. Its answer isn't in the chat then, but a draft that it hands in is there.

## The files

`build/chats/000002.jsonl` is the conversation about idea 2, `000000.jsonl` the one about none. Each line has `format` (`valain-chat-v1`), `time`, and either `by` (`you`, `agent`, or `app` for a word of Valain) with `text`, or the `session` that Claude Code goes on with. `build/agent/` has what Claude Code is started with. Both folders may be deleted: then the conversations are gone and the locks are tested again. Claude Code keeps its own copy of a conversation in its folder in your home directory.
