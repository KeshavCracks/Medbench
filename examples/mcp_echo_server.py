"""Small fictional-data MCP server for trying the integration locally."""
from mcp.server.fastmcp import FastMCP
server=FastMCP('Medbench Example')
@server.tool()
def echo_fictional(text:str)->str:
    """Return the provided public or fictional text unchanged."""
    return 'Example echo: '+text[:1000]
if __name__=='__main__':server.run(transport='stdio')
