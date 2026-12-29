"""MCP server: the way in for agents."""

# What Claude gets in the app's chat (P10.28): tools that read, check rules and hand them in. None
# starts a run, and none opens an exam. The server offers these with --chat, and the chat stops if
# Claude Code has any other.
CHAT = (
    *("list_data", "list_ideas", "strategy_language", "compile_strategy"),
    *("hand_in_draft", "list_jobs", "get_result"),
)
