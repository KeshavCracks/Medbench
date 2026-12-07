"""Add a real Colab badge once the notebook has a published GitHub repository.

Usage: python tools/configure_colab_link.py owner/repository [--ref main]
This updates README.md locally only; it never publishes or contacts a service.
"""
import argparse
import re
from pathlib import Path
from urllib.parse import quote

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('repository',help='GitHub owner/repository, not a URL')
parser.add_argument('--ref',default='main',help='published branch or tag (default: main)')
args=parser.parse_args()
if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',args.repository):
    parser.error('Repository must be owner/repository using letters, numbers, _, -, or .')
if not re.fullmatch(r'[A-Za-z0-9_./-]+',args.ref) or '..' in args.ref:
    parser.error('Invalid branch or tag')
path=Path(__file__).resolve().parents[1]/'README.md'
s=path.read_text();start='<!-- COLAB-LINK-START -->';end='<!-- COLAB-LINK-END -->'
if s.count(start)!=1 or s.count(end)!=1: raise SystemExit('README link markers missing or duplicated')
url='https://colab.research.google.com/github/'+args.repository+'/blob/'+quote(args.ref,safe='')+'/MedWorkbench_Colab.ipynb'
badge=f'[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)]({url})'
before,rest=s.split(start,1);_,after=rest.split(end,1)
path.write_text(before+start+'\n'+badge+'\n'+end+after)
print('Updated the local README badge. Publish the repository and selected ref for the link to work.')
