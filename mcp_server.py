"""The read-only half of repo-reviewer for other AI apps, over MCP: python mcp_server.py

It has no tool that writes to GitHub, because an MCP server can't tell whether a person approved a change.
"""
from mcp.server.fastmcp import FastMCP

from reviewer import github, search

server = FastMCP("repo-reviewer")
server.tool()(github.read_repo)


@server.tool()
def search_guides(query: str) -> list[dict]:
    """Search guides on READMEs, licences, tests, releases, security and contributing. Each result links to its source."""
    return search.search(query)


if __name__ == "__main__":
    server.run()
