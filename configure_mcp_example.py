"""Create, but do not run, a local example MCP configuration."""
import argparse,json,os,sys
from pathlib import Path
root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description='Create an example MCP config; no server is started.')
parser.add_argument('path',nargs='?',default='mcp-example.json',help='New config file (will not overwrite)')
args=parser.parse_args();target=Path(args.path).expanduser()
cfg={'servers':{'example':{'command':str(Path(sys.executable).resolve()),'args':[str(root/'examples'/'mcp_echo_server.py')],'allow_tools':['echo_fictional']}}}
try:
 fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(cfg,f,indent=2);f.write('\n')
 print('Created',target,'— review it before enabling. No server was started.')
except OSError as exc:print('Could not create config:',exc,file=sys.stderr);sys.exit(1)
