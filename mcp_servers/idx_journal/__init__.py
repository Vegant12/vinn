"""idx-journal: the read + gated write MCP server over the git-backed thesis store
(positions/*.md, watchlist/*.md, ledger/predictions.jsonl), serialising writes behind a
compare-and-swap check and an advisory flock (D-02/D-03, JRNL-02/03)."""
