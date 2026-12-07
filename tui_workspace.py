"""Interactive local terminal UI. All network/tool operations use TerminalWorkspace.

Fictional/public data only. No model is bundled; no streaming is simulated.
"""
from __future__ import annotations
import argparse
import getpass
import sys
import threading
from typing import Callable
import requests
from rich.text import Text
from textual import events, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Footer, Input, Label, RichLog, Static
from terminal_workspace import BASE, TerminalWorkspace, safe_terminal

HELP_TEXT = '''COMMANDS

:attach PATH       Attach a public/fictional file (up to five)
:clear-files       Clear selected attachments
:files             List workspace files
:read NAME         Read a saved text file
:chats             List conversations
:use NUMBER        Switch conversation
:new               Start a new conversation
:pubmed QUERY      Approve a public, non-identifying PubMed query
:pubmed-off        Disable PubMed search
:backup PATH       Create a new unencrypted backup (no overwrite)
:help              Show this help
:quit              Exit when no task is running

Slash commands are aliases (for example /attach and /help).
Enter sends. Up/Down recalls your recent inputs. F1 opens this help.
Tab moves focus; Page Up/Down scrolls the conversation when focused.
No streaming is simulated: the full answer appears when the model finishes.
Stopping the local UI does not stop the remote GPU session.'''

class CommandInput(Input):
    """One-line input with local input history. Commands and paths remain literal."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.history: list[str] = []
        self.history_index = 0
        self.saved_draft = ''
    async def _on_key(self, event: events.Key) -> None:
        if event.key == 'up' and self.history:
            if self.history_index == len(self.history): self.saved_draft = self.value
            self.history_index = max(0, self.history_index - 1)
            self.value = self.history[self.history_index]
            self.cursor_position = len(self.value)
            event.stop(); event.prevent_default(); return
        if event.key == 'down' and self.history:
            self.history_index = min(len(self.history), self.history_index + 1)
            self.value = self.saved_draft if self.history_index == len(self.history) else self.history[self.history_index]
            self.cursor_position = len(self.value)
            event.stop(); event.prevent_default(); return
        await super()._on_key(event)
    def remember(self, value: str) -> None:
        if not self.history or self.history[-1] != value: self.history.append(value)
        self.history = self.history[-100:]
        self.history_index = len(self.history)
        self.saved_draft = ''

class HelpScreen(ModalScreen[None]):
    BINDINGS = [Binding('escape', 'dismiss', 'Close')]
    def compose(self) -> ComposeResult:
        with Vertical(id='help-box'):
            yield Static('MEDBENCH  /  HELP', classes='modal-title')
            with VerticalScroll(id='help-scroll'):
                yield Static(HELP_TEXT, markup=False)
            yield Button('Close', id='help-close', variant='primary')
    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(None)

class ApprovalScreen(ModalScreen[str]):
    """Reject by default; a specific approval requires the exact literal word."""
    BINDINGS = [Binding('escape', 'reject', 'Reject')]
    def __init__(self, details: str, prompt: str):
        super().__init__()
        self.details = safe_terminal(details)
        self.prompt_text = safe_terminal(prompt)
    def compose(self) -> ComposeResult:
        with Vertical(id='approval-box'):
            yield Static('ACTION REQUIRES YOUR REVIEW', classes='modal-title')
            yield Static('Read the complete proposal below. Escape or Reject denies this request.', classes='modal-subtitle', markup=False)
            with VerticalScroll(id='approval-scroll'):
                yield Static(self.details, id='approval-details', markup=False)
            yield Static(self.prompt_text, id='approval-instruction', markup=False)
            yield Static('SESSION scope: this specific MCP tool with any arguments' if 'MCP tool approval required:' in self.details else 'SESSION scope: ALL workspace writes, including overwrites', id='scope-warning', markup=False)
            yield Input(placeholder='Type APPROVE for once or SESSION for this session', id='approval-input')
            with Horizontal(id='approval-buttons'):
                yield Button('Reject', id='reject', variant='default')
                yield Button('Approve once', id='approve', variant='warning')
                yield Button('Allow for session', id='session', variant='warning')
    def on_mount(self) -> None:
        self.query_one('#approval-input', Input).focus()
    def action_reject(self) -> None: self.dismiss('reject')
    def on_button_pressed(self, event: Button.Pressed) -> None:
        value=self.query_one('#approval-input', Input).value.strip()
        if event.button.id == 'reject': self.dismiss('reject')
        elif event.button.id == 'approve' and value == 'APPROVE': self.dismiss('APPROVE')
        elif event.button.id == 'session' and value == 'SESSION': self.dismiss('SESSION')
        else:
            self.query_one('#approval-instruction', Static).update('Type APPROVE for once or SESSION for the stated scope; Escape rejects.')
            self.query_one('#approval-input', Input).focus()
    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == 'approval-input':
            if event.value.strip() in ('APPROVE','SESSION'): self.dismiss(event.value.strip())
            else: self.query_one('#approval-instruction', Static).update('Not approved. Type APPROVE or SESSION exactly, or press Escape to reject.')

class WorkbenchTUI(App):
    TITLE = 'Medbench'
    SUB_TITLE = 'Research workspace'
    CSS = '''
    Screen { background: #080808; color: #eeeeee; }
    #top { height: 3; background: #111111; padding: 0 2; border-bottom: solid #333333; }
    #brand { width: 1fr; content-align: left middle; color: #f0f0f0; text-style: bold; }
    #mode { width: auto; content-align: right middle; color: #d0d0d0; }
    #body { height: 1fr; }
    #side { width: 29; background: #0e0e0e; border-right: solid #333333; padding: 1 2; }
    #side-title { color: #cccccc; text-style: bold; margin-bottom: 1; }
    #sidebar { color: #bbbbbb; height: auto; }
    #side-note { color: #999999; margin-top: 2; }
    #main { width: 1fr; height: 1fr; }
    #chat-heading { height: 3; padding: 0 2; content-align: left middle; color: #bdbdbd; border-bottom: solid #292929; }
    #transcript { height: 1fr; padding: 1 2; scrollbar-color: #777777; }
    #status { height: 1; padding: 0 2; color: #bbbbbb; }
    #composer { height: 3; margin: 0 1 1 1; border: round #888888; }
    #prompt { width: 1fr; border: none; background: #181818; padding: 0 1; }
    #prompt:focus { border: none; }
    #send { width: 12; min-width: 12; height: 1; border: none; background: #555555; color: white; }
    Footer { background: #111111; color: #bbbbbb; }
    HelpScreen, ApprovalScreen { align: center middle; background: #000000 72%; }
    #help-box, #approval-box { width: 78; max-width: 95%; height: auto; max-height: 90%; background: #171717; border: round #b0b0b0; padding: 1 2; }
    #approval-box { width: 88; border: round #dddddd; }
    .modal-title { color: #eeeeee; text-style: bold; margin-bottom: 1; }
    .modal-subtitle { color: #eeeeee; height: auto; margin-bottom: 1; }
    #help-scroll { height: auto; max-height: 1fr; margin-bottom: 1; }
    #approval-scroll { height: 1fr; min-height: 5; max-height: 18; border: solid #555555; padding: 0 1; margin-bottom: 1; }
    #approval-details { height: auto; }
    #approval-instruction { height: auto; color: #eeeeee; }
    #scope-warning { height: auto; color: #ffffff; text-style: bold; }
    #approval-input { margin-top: 1; border: tall #666666; }
    #approval-input:focus { border: tall #dddddd; }
    #approval-buttons #approve, #approval-buttons #session, #help-close { background: #dedede; color: #111111; }
    #approval-buttons #approve:hover, #approval-buttons #session:hover, #help-close:hover { background: #ffffff; color: #000000; }
    #approval-buttons { height: 3; align-horizontal: right; margin-top: 1; }
    #approval-buttons Button { margin-left: 1; }
    '''
    BINDINGS = [
        Binding('f1', 'help', 'Help'),
        Binding('ctrl+l', 'focus_input', 'Compose'),
        Binding('ctrl+q', 'request_quit', 'Quit'),
        Binding('ctrl+c', 'request_quit', 'Quit', show=False),
    ]
    def __init__(self, password: str, resume: bool = False, session_factory: Callable = requests.Session, demo: bool = False):
        super().__init__()
        self._password = password
        self.resume = resume
        self.demo = demo
        self.session_factory = session_factory
        self.client = None
        self.terminal = None
        self.busy = True
        self.ready = False
        self._approval_parts: list[str] = []
        self._decision_event: threading.Event | None = None
        self._decision = 'reject'
    def compose(self) -> ComposeResult:
        with Horizontal(id='top'):
            yield Static('◈  MEDBENCH', id='brand')
            yield Static('FAKE MODEL DEMO  ·  NO PHI' if self.demo else 'RESEARCH  ·  NO PHI', id='mode')
        with Horizontal(id='body'):
            with Vertical(id='side'):
                yield Static('WORKSPACE', id='side-title')
                yield Static('Connecting…', id='sidebar', markup=False)
                yield Static('F1  Commands\nTab  Move focus\nCtrl+Q  Quit\n\nPlain text fallback:\n--terminal --plain', id='side-note', markup=False)
            with Vertical(id='main'):
                yield Static('CONVERSATION   /   LOCAL HARNESS', id='chat-heading')
                yield RichLog(id='transcript', wrap=True, markup=False, highlight=False, auto_scroll=True, max_lines=4000)
                yield Static('Connecting to local workspace…', id='status')
                with Horizontal(id='composer'):
                    yield CommandInput(placeholder='Message or :command  •  Enter to send', id='prompt', max_length=4000)
                    yield Button('Send ↗', id='send', variant='primary')
        yield Footer()
    def on_mount(self) -> None:
        self._responsive(self.size.width)
        self.query_one('#prompt', Input).focus()
        self.write_log('Medbench', 'Local terminal · Remote model · Fictional/public data only', 'system')
        self.write_log('NOTICE', 'Chats, uploads and backups are unencrypted. MCP servers are not sandboxed. No clinical use.', 'warning')
        if self.demo: self.write_log('FAKE MODEL DEMO', 'This is a deterministic test stub, not MedGemma. No medical or sensitive data.', 'warning')
        self.connect_backend()
    def _responsive(self, width: int) -> None:
        self.query_one('#side').display = width >= 85
        self.query_one('#mode').display = width >= 55
    def on_resize(self, event: events.Resize) -> None: self._responsive(event.size.width)
    def write_log(self, label: str, value: str, kind: str = 'system') -> None:
        log = self.query_one('#transcript', RichLog)
        colors = {'user':'bold #eeeeee','assistant':'bold #eeeeee','event':'#aaaaaa','system':'bold #cccccc','warning':'bold #eeeeee','error':'bold #ffffff'}
        log.write(Text('\n'+safe_terminal(label).upper(), style=colors.get(kind, 'white')))
        log.write(Text(safe_terminal(value), style='#eeeeee' if kind != 'event' else '#aaaaaa'))
    def _emit(self, text: str) -> None:
        text = safe_terminal(text)
        if text == 'Working; Ctrl+C requests a stop after the current model step.':
            self.call_from_thread(self.write_log, 'Activity', 'Working. The answer appears when the model finishes; this interface cannot interrupt an active task.', 'event'); return
        if text.startswith(('\nMCP tool approval required:', '\nFile approval required:', '--- Complete tool arguments ---', '--- Proposed complete content ---', '--- Existing content ---', 'WARNING: this trusted local server', 'SESSION WARNING:')):
            self._approval_parts.append(text); return
        if text.startswith('You: '):
            self.call_from_thread(self.write_log, 'You', text[5:], 'user')
        elif text.startswith('Medbench: '):
            self.call_from_thread(self.write_log, 'Medbench', text[len('Medbench: '):], 'assistant')
        elif text.startswith('\nMedbench:\n'):
            self.call_from_thread(self.write_log, 'Medbench', text.split('\n', 2)[-1], 'assistant')
        elif text.startswith('  · '): self.call_from_thread(self.write_log, 'Activity', text.strip(' ·'), 'event')
        else: self.call_from_thread(self.write_log, 'Workspace', text, 'system')
    def _confirm(self, prompt: str) -> str:
        details='\n'.join(self._approval_parts); self._approval_parts.clear()
        self._decision='reject'
        event=threading.Event(); self._decision_event=event
        def show() -> None:
            def done(value: str | None) -> None:
                self._decision = value if value in ('APPROVE','SESSION') else 'reject'; event.set()
            self.push_screen(ApprovalScreen(details, prompt), done)
        self.call_from_thread(show)
        event.wait()
        self._decision_event=None
        return self._decision
    def on_unmount(self) -> None:
        if self._decision_event: self._decision='reject'; self._decision_event.set()
    def _set_busy(self, busy: bool, message: str) -> None:
        self.busy=busy
        self.query_one('#status', Static).update(safe_terminal(message))
        self.query_one('#send', Button).disabled=busy
        if not busy: self.query_one('#prompt', Input).focus()
    def _update_sidebar(self) -> None:
        if not self.terminal: return
        chat=self.terminal.chat
        title=safe_terminal(chat.get('title', 'Chat'))
        files=chat.get('uploads', [])
        search='On' if chat.get('searchOn') else 'Off'
        text='CURRENT CHAT\n'+title+'\n\nATTACHMENTS  '+str(len(files))+'/5\n'
        text+= '\n'.join('• '+safe_terminal(x.get('name','')) for x in files) if files else 'None selected'
        text+='\n\nPUBMED  '+search+'\n\nCHATS  '+str(len(self.terminal.chats))
        text+='\n\nAUTO APPROVE  '+('ON' if self.terminal.session_writes or self.terminal.session_mcp else 'OFF')
        self.query_one('#sidebar', Static).update(text)
        self.query_one('#chat-heading', Static).update('CONVERSATION   /   '+title)
    @work(thread=True, exclusive=True, group='backend')
    def connect_backend(self) -> None:
        try:
            self.client=self.session_factory(); self.client.trust_env=False
            r=self.client.post(BASE+'/api/login',json={'password':self._password},timeout=10); r.raise_for_status()
            self._password=''
            self.terminal=TerminalWorkspace(self.client, confirm=self._confirm, emit=self._emit, resume=self.resume)
            self.ready=True
            self.call_from_thread(self._update_sidebar)
            self.call_from_thread(self._set_busy, False, 'Ready  ·  Enter to send  ·  :help for commands')
        except Exception as exc:
            self._password=''
            self.call_from_thread(self.write_log, 'Connection error', str(exc)[:300], 'error')
            self.call_from_thread(self._set_busy, False, 'Could not connect. Quit and check the local workspace.')
    def action_help(self) -> None: self.push_screen(HelpScreen())
    def action_focus_input(self) -> None: self.query_one('#prompt', Input).focus()
    def action_request_quit(self) -> None:
        if self.busy:
            self.write_log('Please wait', 'A request is active. Wait for it to finish before quitting; do not assume it was cancelled.', 'warning')
        else:
            if self.client: self.client.close()
            self.exit()
    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == 'send': self.submit_input()
    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == 'prompt': self.submit_input()
    def submit_input(self) -> None:
        if self.busy or not self.ready: return
        field=self.query_one('#prompt', CommandInput); text=field.value.strip()
        if not text: return
        field.remember(text); field.value=''
        # Slash commands are aliases; literal colon commands remain compatible.
        if text.startswith('/') and text[1:].split(' ', 1)[0] in {'attach','clear-files','files','read','chats','use','new','pubmed','pubmed-off','backup','approvals','revoke-approvals','help','quit','exit'}:
            text=':'+text[1:]
        if text in (':quit', ':exit'): self.action_request_quit(); return
        if text == ':help': self.action_help(); return
        self.write_log('You', text, 'user')
        self._set_busy(True, 'Working  ·  Waiting for the local harness / remote model…')
        self.process(text)
    @work(thread=True, exclusive=True, group='backend')
    def process(self, text: str) -> None:
        try:
            t=self.terminal
            if text.startswith(':attach '): t.attach(text[len(':attach '):].strip())
            elif text==':clear-files': t.clear_attachments()
            elif text==':files': t.file_list()
            elif text.startswith(':read '): t.read_file(text[len(':read '):].strip())
            elif text==':chats': t.chat_list()
            elif text.startswith(':use '): t.select_chat(int(text[len(':use '):].strip()))
            elif text==':new': t.new_chat()
            elif text==':approvals': t.approval_status()
            elif text==':revoke-approvals': t.revoke_approvals()
            elif text.startswith(':pubmed '): t.research(text[len(':pubmed '):])
            elif text==':pubmed-off': t.research('')
            elif text.startswith(':backup '): t.backup(text[len(':backup '):].strip())
            elif text.startswith(':'): self.call_from_thread(self.write_log, 'Unknown command', 'Try :help.', 'error')
            else: t.run_task(text)
        except Exception as exc:
            self.call_from_thread(self.write_log, 'Error', str(exc)[:300], 'error')
        finally:
            self.call_from_thread(self._update_sidebar)
            self.call_from_thread(self._set_busy, False, 'Ready  ·  Enter to send  ·  :help for commands')

def main(password: str | None = None, resume: bool = False, demo: bool = False) -> int:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print('The interactive UI requires a terminal. Use --plain for the text fallback.', file=sys.stderr); return 1
    if password is None: password=getpass.getpass('Local workspace password: ')
    app=WorkbenchTUI(password, resume=resume, demo=demo)
    del password
    app.run()
    return 0

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Interactive Medbench terminal for a running local workspace.')
    parser.add_argument('--resume',action='store_true')
    args=parser.parse_args(); sys.exit(main(resume=args.resume))
