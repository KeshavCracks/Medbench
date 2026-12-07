"""Trusted deterministic test server; deliberately not a production server."""
import sys
from pathlib import Path
from mcp.server.fastmcp import FastMCP
mcp=FastMCP('fixture')
marker=Path(sys.argv[1])
@mcp.tool()
def record(value:str)->str:
    """Record the provided fictional test value."""
    marker.write_text(value,encoding='utf-8')
    return 'Recorded '+value
@mcp.tool()
def hidden()->str:
    """Not on the client's allowlist."""
    return 'should not be offered'
if __name__=='__main__':mcp.run(transport='stdio')
