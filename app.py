"""Arkadia Telegram App — local Windows desktop utility."""
import sys
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from tkinter import ttk, messagebox, simpledialog
import webbrowser

from telegram_api import TelegramClient, TelegramError, merge_chat, utc_stamp
from vault import BotVault, VaultError

VERSION = "1.0.9"
BG = "#0b1018"
SIDEBAR = "#101824"
PANEL = "#141f2d"
BORDER = "#263547"
INK = "#e7eef7"
MUTED = "#8e9eb3"
CYAN = "#47d8d0"
GREEN = "#52df9a"
AMBER = "#f4b75f"
RED = "#ff7889"
FONT = "Segoe UI"


def colorref(hex_color):
    """Convert RGB hex to the Windows COLORREF (0x00BBGGRR) format."""
    red, green, blue = bytes.fromhex(hex_color.lstrip("#"))
    return red | (green << 8) | (blue << 16)


def dark_titlebar(window):
    """Apply native DWM non-client colours, retaining standard window controls."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
        user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetAncestor.restype = wintypes.HWND
        dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                             ctypes.c_void_p, wintypes.DWORD]
        dwm.DwmSetWindowAttribute.restype = ctypes.c_long
        # Tk's winfo_id can refer to an inner child HWND; colour the outer frame.
        hwnd = user32.GetAncestor(window.winfo_id(), 2)
        if not hwnd:
            return
        def apply(attribute, value):
            return dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))
        dark = wintypes.BOOL(True)
        if apply(20, dark) != 0:
            apply(19, dark)  # Legacy Windows 10 fallback.
        # Explicit Windows 11 colours also work when the system theme is light.
        apply(35, wintypes.DWORD(colorref(BG)))
        apply(36, wintypes.DWORD(colorref(INK)))
        apply(34, wintypes.DWORD(colorref(BORDER)))
        user32.RedrawWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
        user32.RedrawWindow.restype = wintypes.BOOL
        user32.RedrawWindow(hwnd, None, None, 0x0400 | 0x0100 | 0x0001)
    except (OSError, AttributeError, tk.TclError):
        # Unsupported DWM configurations can retain native system colours.
        pass


def pretty_key(value):
    return value.replace("_"," ").capitalize()


def local_date(value):
    if not value:
        return "—"
    try:
        if isinstance(value,(float,int)):
            return datetime.fromtimestamp(value).strftime("%d %b %Y, %H:%M")
        return datetime.fromisoformat(value).astimezone().strftime("%d %b %Y, %H:%M")
    except (ValueError,TypeError,OverflowError):
        return "—"


def destination_table_text(rows):
    """Export the three displayed columns as a clipboard-ready TSV table."""
    def cell(value):
        return str(value).replace("\t", " ").replace("\r", " ").replace("\n", " ")

    lines = ["Name\tType\tChat ID"]
    lines.extend("\t".join(cell(value) for value in row) for row in rows)
    return "\n".join(lines)


class ArkadiaApp:
    def __init__(self, root):
        self.root = root
        self.vault = BotVault()
        self.bots = self.vault.load() if sys.platform=="win32" else []
        self.executor=ThreadPoolExecutor(max_workers=1)
        self.future=None
        self.selected=None
        self.chat_id=None
        self.bot_ids=[]
        self.busy=False
        self.buttons={}
        self.root.title(f"Arkadia Telegram App  ·  {VERSION}")
        self.root.geometry("1280x800")
        self.root.minsize(1020,660)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW",self.close)
        self.style()
        self.build()
        self.root.after(100,lambda:dark_titlebar(self.root))
        self.refresh_bot_list()
        self.set_status("Ready. Add a bot to get started." if not self.bots else "Saved bots loaded from Windows encrypted storage.")
        if sys.platform!="win32":
            self.set_status("Development mode: tokens will not be saved outside Windows.",AMBER)

    def style(self):
        style=ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".",font=(FONT,10),background=BG,foreground=INK)
        style.configure("TFrame",background=BG)
        style.configure("Panel.TFrame",background=PANEL)
        style.configure("Side.TFrame",background=SIDEBAR)
        style.configure("TButton",font=(FONT,10,"bold"),padding=(12,9),background="#263547",foreground=INK,borderwidth=0,relief="flat")
        style.map("TButton",background=[("disabled","#1a2533"),("active","#344b60")],foreground=[("disabled","#607187")])
        style.configure("Accent.TButton",background=CYAN,foreground="#092026",font=(FONT,10,"bold"))
        style.map("Accent.TButton",background=[("disabled","#263b40"),("active","#70ebe3")],foreground=[("disabled","#728d90")])
        style.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=INK,borderwidth=0,bordercolor=BORDER,lightcolor=PANEL,darkcolor=PANEL,focuscolor=BORDER,rowheight=33,font=(FONT,10))
        style.configure("Treeview.Heading",background="#1d2b3b",foreground=MUTED,font=(FONT,10,"bold"),padding=(8,8),relief="flat")
        style.map("Treeview",background=[("selected","#24464c")],foreground=[("selected",INK)])
        style.configure("Dark.Vertical.TScrollbar",background="#34465a",troughcolor=PANEL,
                        bordercolor=PANEL,lightcolor="#34465a",darkcolor="#34465a",
                        arrowcolor=MUTED,borderwidth=0,relief="flat",arrowsize=12)
        style.map("Dark.Vertical.TScrollbar",background=[("active","#4c627a"),("pressed","#54718b")],
                  arrowcolor=[("active",INK)])

    def label(self,parent,text="",size=10,color=INK,bold=False,bg=BG,**kw):
        return tk.Label(parent,text=text,font=(FONT,size,"bold" if bold else "normal"),fg=color,bg=bg,anchor="w",**kw)

    def panel(self,parent,bg=PANEL):
        return tk.Frame(parent,bg=bg,highlightbackground=BORDER,highlightthickness=1)

    def btn(self,parent,name,text,command,accent=False,**pack):
        b=ttk.Button(parent,text=text,command=command,style="Accent.TButton" if accent else "TButton")
        self.buttons[name]=b
        if pack:
            b.pack(**pack)
        return b

    def build(self):
        top=tk.Frame(self.root,bg=BG)
        top.pack(fill="x",padx=22,pady=(18,14))
        logo=tk.Label(top,text="A",font=(FONT,20,"bold"),fg=CYAN,bg="#153c42",width=3,height=1,padx=5,pady=7)
        logo.pack(side="left",padx=(0,13))
        branding=tk.Frame(top,bg=BG)
        branding.pack(side="right",anchor="e",padx=(16,0))
        self.label(branding,f"Version {VERSION}",10,MUTED,bold=True).pack(anchor="e")
        attribution=tk.Frame(branding,bg=BG)
        attribution.pack(anchor="e",pady=(5,0))
        self.label(attribution,"Created by JT4G  ·  ",10,MUTED).pack(side="left")
        credit=self.label(attribution,"jt4g.com",10,CYAN,cursor="hand2",takefocus=True)
        credit.configure(font=(FONT,10,"underline"))
        credit.pack(side="left")
        credit.bind("<Button-1>",lambda _:webbrowser.open("https://jt4g.com"))
        credit.bind("<Return>",lambda _:webbrowser.open("https://jt4g.com"))
        credit.bind("<space>",lambda _:webbrowser.open("https://jt4g.com"))
        title=tk.Frame(top,bg=BG);title.pack(side="left")
        self.label(title,"Arkadia Telegram App",22,bold=True).pack(anchor="w")
        self.label(title,"Bot management & notification destinations",10,MUTED).pack(anchor="w")
        body=tk.Frame(self.root,bg=BG)
        body.pack(fill="both",expand=True,padx=22)
        body.grid_columnconfigure(1,weight=1)
        body.grid_rowconfigure(0,weight=1)
        left=self.panel(body,SIDEBAR);left.grid(row=0,column=0,sticky="nsew",padx=(0,12))
        left.configure(width=230)
        left.grid_propagate(False)
        left.grid_columnconfigure(0,weight=1)
        left.grid_rowconfigure(2,weight=1)
        left.grid_rowconfigure(3,weight=0)
        self.label(left,"Saved bots",13,bold=True,bg=SIDEBAR).grid(row=0,column=0,sticky="ew",padx=14,pady=(15,6))
        self.btn(left,"add","+ Add bot",self.add_bot,True).grid(row=1,column=0,sticky="ew",padx=14,pady=(0,10))
        self.botlist=tk.Listbox(left,bg=SIDEBAR,fg=INK,selectbackground="#24464c",selectforeground=CYAN,
                                highlightthickness=0,borderwidth=0,font=(FONT,11),activestyle="none",
                                exportselection=False,selectmode="browse")
        self.botlist.grid(row=2,column=0,sticky="nsew",padx=10,pady=(0,7))
        self.botlist.bind("<<ListboxSelect>>",self.bot_changed)
        leftactions=tk.Frame(left,bg=SIDEBAR);leftactions.grid(row=3,column=0,sticky="ew",padx=14,pady=(0,14))
        self.btn(leftactions,"rotate","Update token",self.update_token,fill="x",pady=(0,6))
        self.btn(leftactions,"remove","Remove bot",self.remove_bot,fill="x",pady=(0,8))
        self.label(leftactions,"Tokens encrypted by Windows",9,MUTED,bg=SIDEBAR,wraplength=190).pack(anchor="w")

        right=tk.Frame(body,bg=BG);right.grid(row=0,column=1,sticky="nsew")
        right.grid_columnconfigure(0,weight=1);right.grid_rowconfigure(2,weight=1)
        topcards=tk.Frame(right,bg=BG);topcards.grid(row=0,column=0,sticky="ew",pady=(0,12))
        for i in range(3):topcards.grid_columnconfigure(i,weight=1,uniform="cards")
        self.bot_name,self.bot_sub=self.card(topcards,0,"BOT IDENTITY")
        self.hook_title,self.hook_sub=self.card(topcards,1,"WEBHOOK")
        self.chat_count,self.chat_sub=self.card(topcards,2,"KNOWN DESTINATIONS")
        actions=tk.Frame(right,bg=BG);actions.grid(row=1,column=0,sticky="ew",pady=(0,10))
        self.btn(actions,"discover","Discover chats",self.discover,True,side="left",padx=(0,7))
        self.btn(actions,"manual","Lookup chat",self.manual,side="left",padx=(0,7))
        self.btn(actions,"refresh","Refresh bot info",self.refresh_info,side="left",padx=(0,7))
        self.btn(actions,"copyid","Copy Bot ID",self.copy_selected_id,side="right")
        self.btn(actions,"copyname","Copy username",self.copy_username,side="right",padx=(0,7))
        middle=tk.Frame(right,bg=BG);middle.grid(row=2,column=0,sticky="nsew")
        middle.grid_columnconfigure(0,weight=3,minsize=420)
        middle.grid_columnconfigure(1,weight=2,minsize=260)
        middle.grid_rowconfigure(0,weight=1)
        tablebox=self.panel(middle);tablebox.grid(row=0,column=0,sticky="nsew",padx=(0,10))
        self.label(tablebox,"Notification destinations",13,bold=True,bg=PANEL).pack(anchor="w",padx=14,pady=(13,3))
        self.label(tablebox,"Discovered and manually added chats",9,MUTED,bg=PANEL).pack(anchor="w",padx=14,pady=(0,12))
        tbl=tk.Frame(tablebox,bg=PANEL);tbl.pack(fill="both",expand=True,padx=10,pady=(0,8))
        tbl.grid_columnconfigure(0,weight=1);tbl.grid_rowconfigure(0,weight=1)
        self.tree=ttk.Treeview(tbl,columns=("name","type","id"),show="headings",selectmode="browse")
        self.tree.heading("name",text="Name");self.tree.heading("type",text="Type");self.tree.heading("id",text="Chat ID")
        self.tree.column("name",width=155,minwidth=90,stretch=True)
        self.tree.column("type",width=82,minwidth=60,stretch=False)
        self.tree.column("id",width=130,minwidth=115,stretch=True)
        self.tree.grid(row=0,column=0,sticky="nsew")
        scrollbar=ttk.Scrollbar(tbl,orient="vertical",command=self.tree.yview,style="Dark.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=scrollbar.set);scrollbar.grid(row=0,column=1,sticky="ns")
        self.tree.bind("<<TreeviewSelect>>",self.chat_changed)
        self.tree.bind("<Double-1>",lambda _: self.inspect())
        self.tree.bind("<Button-3>",self.chat_context_menu)
        self.tree.bind("<Control-c>",self.copy_chat_shortcut)
        self.tree.bind("<Control-C>",self.copy_chat_shortcut)
        self.tree.bind("<Control-Shift-c>",self.copy_all_shortcut)
        self.tree.bind("<Control-Shift-C>",self.copy_all_shortcut)
        self.chat_menu=None
        self.btn(tablebox,"copyall","Copy all destinations",self.copy_all_destinations,fill="x",padx=10,pady=(0,8))
        self.label(tablebox,"Telegram does not expose a full chat-membership list.",9,MUTED,bg=PANEL,wraplength=400).pack(anchor="w",padx=14,pady=(0,12))

        details=self.panel(middle);details.grid(row=0,column=1,sticky="nsew")
        self.label(details,"Details",13,bold=True,bg=PANEL).pack(anchor="w",padx=14,pady=(13,6))
        self.detail_title=self.label(details,"Select a chat",13,CYAN,bold=True,bg=PANEL,wraplength=275)
        self.detail_title.pack(fill="x",padx=14,pady=(0,6))
        detwrap=tk.Frame(details,bg=PANEL);detwrap.pack(fill="both",expand=True,padx=12,pady=(0,8))
        self.detail=tk.Text(detwrap,bg=PANEL,fg=INK,font=(FONT,10),highlightthickness=0,borderwidth=0,wrap="word",height=11,cursor="arrow",padx=3,pady=3)
        detscroll=ttk.Scrollbar(detwrap,orient="vertical",command=self.detail.yview,style="Dark.Vertical.TScrollbar")
        self.detail.configure(yscrollcommand=detscroll.set);detscroll.pack(side="right",fill="y");self.detail.pack(fill="both",expand=True)
        self.detail.configure(state="disabled")
        detbtns=tk.Frame(details,bg=PANEL);detbtns.pack(fill="x",padx=12,pady=(0,12))
        self.btn(detbtns,"inspect","Inspect permissions",self.inspect,fill="x",pady=(0,6))
        self.btn(detbtns,"copychat","Copy Chat ID",self.copy_chat,fill="x",pady=(0,6))
        self.btn(detbtns,"test","Send test message",self.test_message,True,fill="x",pady=(0,6))
        self.btn(detbtns,"forget","Forget destination",self.forget_chat,fill="x")
        status=tk.Frame(self.root,bg=BG);status.pack(fill="x",padx=22,pady=(11,13))
        self.status=self.label(status,"",10,MUTED,wraplength=900)
        self.status.pack(side="left",fill="x",expand=True)

    def card(self,parent,col,label):
        p=self.panel(parent);p.grid(row=0,column=col,sticky="nsew",padx=(0 if col==0 else 6,0))
        self.label(p,label,9,MUTED,bold=True,bg=PANEL).pack(anchor="w",padx=14,pady=(12,5))
        value=self.label(p,"—",17,bold=True,bg=PANEL,wraplength=260)
        value.pack(fill="x",padx=14)
        sub=self.label(p,"",9,MUTED,bg=PANEL,wraplength=260)
        sub.pack(fill="x",padx=14,pady=(3,12))
        return value,sub

    def set_status(self,text,color=MUTED):
        self.status.configure(text=text,fg=color)

    def current(self):
        return next((bot for bot in self.bots if str(bot["info"]["id"])==self.selected),None)

    def current_chat(self):
        bot=self.current()
        return bot.get("chats",{}).get(self.chat_id) if bot and self.chat_id else None

    def update_buttons(self):
        bot=bool(self.current());chat=bool(self.current_chat())
        self.buttons["copyid"].configure(text="Copy Chat ID" if chat else "Copy Bot ID")
        for name,b in self.buttons.items():
            enabled=not self.busy and (name=="add" or (bot and name not in {"inspect","copychat","test","forget"}) or (chat and name in {"inspect","copychat","test","forget"}))
            if name=="copyall":
                enabled=not self.busy and bot and bool(self.tree.get_children())
            b.configure(state="normal" if enabled else "disabled")

    def save(self):
        if sys.platform!="win32":
            return False
        try:
            self.vault.save(self.bots)
            return True
        except VaultError as exc:
            messagebox.showerror("Secure storage failed",str(exc),parent=self.root)
            self.set_status("Changes are in memory only; encrypted storage failed.",RED)
            return False

    def refresh_bot_list(self, choose=None):
        selected=choose or self.selected
        self.botlist.delete(0,tk.END)
        self.bot_ids=[]
        for bot in self.bots:
            info=bot["info"]
            self.bot_ids.append(str(info["id"]))
            self.botlist.insert(tk.END,info.get("first_name") or info.get("username") or str(info["id"]))
        if selected in self.bot_ids:
            idx=self.bot_ids.index(selected)
        else:
            idx=0 if self.bot_ids else None
        if idx is not None:
            self.botlist.selection_set(idx);self.botlist.see(idx);self.selected=self.bot_ids[idx]
        else:
            self.selected=None
        self.chat_id=None
        self.render()

    def bot_changed(self,_=None):
        selected=self.botlist.curselection()
        if selected:
            new=self.bot_ids[selected[0]]
            if new!=self.selected:
                self.selected=new;self.chat_id=None;self.render()

    def render(self):
        bot=self.current()
        selection=self.chat_id
        self.tree.delete(*self.tree.get_children())
        if bot:
            info=bot["info"];hook=bot.get("webhook")
            self.bot_name.configure(text=info.get("first_name","Telegram bot"))
            self.bot_sub.configure(text=f"@{info.get('username','—')}  ·  ID {info['id']}")
            if hook is None:
                self.hook_title.configure(text="Unknown",fg=AMBER);self.hook_sub.configure(text="Refresh bot info to check.")
            else:
                self.hook_title.configure(text="Configured" if hook["configured"] else "Not configured",fg=AMBER if hook["configured"] else GREEN)
                self.hook_sub.configure(text=f"{hook.get('pending',0)} incoming updates waiting"+(f"  ·  {hook['host']}" if hook["host"] else ""))
            chats=bot.get("chats",{})
            self.chat_count.configure(text=str(len(chats)),fg=INK)
            self.chat_sub.configure(text="Private chats, groups and channels")
            for record in sorted(chats.values(),key=lambda x:(x.get("type",""),x.get("name","").lower())):
                self.tree.insert("","end",iid=record["id"],values=(record["name"],record["type"].capitalize(),record["id"]))
            if selection in chats:
                self.tree.selection_set(selection);self.chat_id=selection
            else:
                self.chat_id=None
        else:
            self.bot_name.configure(text="No bot selected");self.bot_sub.configure(text="Add your first Telegram bot")
            self.hook_title.configure(text="—",fg=INK);self.hook_sub.configure(text="Webhook status")
            self.chat_count.configure(text="0");self.chat_sub.configure(text="Discover or add destinations")
            self.chat_id=None
        self.render_detail();self.update_buttons()

    def render_detail(self):
        chat=self.current_chat();bot=self.current()
        lines=[]
        if chat:
            self.detail_title.configure(text=chat["name"])
            lines=[f"Chat ID: {chat['id']}",f"Type: {chat['type']}",f"Username: @{chat['username']}" if chat.get("username") else "Username: —",
                   f"Source: {chat.get('source','—')}",f"Bot membership: {chat.get('membership','Not checked')}",f"Last checked: {local_date(chat.get('seen'))}"]
            if chat.get("description"):
                lines.extend(["","Description",str(chat["description"])])
            if chat.get("permissions"):
                lines.extend(["","Bot permissions"]+[f"{pretty_key(k)}: {'Yes' if v else 'No'}" for k,v in sorted(chat["permissions"].items())])
        elif bot:
            self.detail_title.configure(text="Bot capabilities")
            info=bot["info"];hook=bot.get("webhook") or {}
            lines=[f"Bot ID: {info['id']}", f"Username: @{info.get('username','—')}", ""]
            for key,value in info.items():
                if isinstance(value,bool):
                    lines.append(f"{pretty_key(key)}: {'Yes' if value else 'No'}")
            if hook:
                lines.extend(["",f"Incoming updates waiting: {hook.get('pending',0)}",
                              "These are incoming events awaiting delivery or acknowledgement, not failed outgoing messages."])
            if hook.get("configured"):
                lines.extend(["","Webhook",f"Host: {hook.get('host','—')}",f"Last error: {local_date(hook.get('last_error_date'))}"])
            lines.extend(["","Select a chat to view its details and send a test message."])
        else:
            self.detail_title.configure(text="Get started")
            lines=["Add a bot using its BotFather token.","","Your saved bots and conversation destinations are encrypted locally on Windows.","","No token is sent anywhere except Telegram's official API."]
        self.detail.configure(state="normal");self.detail.delete("1.0","end");self.detail.insert("1.0","\n".join(lines));self.detail.configure(state="disabled")

    def chat_changed(self,_=None):
        selection=self.tree.selection()
        self.chat_id=selection[0] if selection else None
        self.render_detail();self.update_buttons()

    def close_chat_menu(self):
        popup=self.chat_menu
        self.chat_menu=None
        if popup is not None:
            try:
                if popup.grab_current() == popup:
                    popup.grab_release()
                popup.destroy()
            except tk.TclError:
                pass

    def chat_context_menu(self,event):
        if self.busy:return
        row=self.tree.identify_row(event.y)
        if not row:return
        self.close_chat_menu()
        self.tree.selection_set(row);self.tree.focus(row);self.chat_changed()
        chat=self.current_chat()
        if not chat:return
        # A non-native popup avoids the old Win32 menu font, border and DPI mismatch.
        popup=tk.Toplevel(self.root,bg=PANEL,highlightbackground=BORDER,highlightthickness=1)
        self.chat_menu=popup
        popup.withdraw()
        popup.overrideredirect(True)
        popup.transient(self.root)
        frame=tk.Frame(popup,bg=PANEL,padx=4,pady=4)
        frame.pack(fill="both",expand=True)

        def invoke(action):
            self.close_chat_menu()
            self.tree.focus_set()
            action()

        buttons=[]
        for label, action, enabled in (
            ("Copy Chat ID",self.copy_chat,True),
            ("Copy username",self.copy_username,bool(chat.get("username"))),
            ("Copy all destinations",self.copy_all_destinations,True),
            ("Inspect permissions",self.inspect,True),
        ):
            button=tk.Button(frame,text=label,command=lambda a=action:invoke(a),
                             font=(FONT,10),anchor="w",bg=PANEL,fg=INK,
                             activebackground="#24464c",activeforeground=INK,
                             disabledforeground=MUTED,relief="flat",borderwidth=0,
                             highlightthickness=0,padx=12,pady=6,
                             width=21,takefocus=enabled,
                             state="normal" if enabled else "disabled",cursor="hand2" if enabled else "arrow")
            button.pack(fill="x")
            if enabled:
                buttons.append(button)
                button.bind("<Enter>",lambda e:e.widget.configure(bg="#24464c"))
                button.bind("<Leave>",lambda e:e.widget.configure(bg=PANEL))
                button.bind("<FocusIn>",lambda e:e.widget.configure(bg="#24464c"))
                button.bind("<FocusOut>",lambda e:e.widget.configure(bg=PANEL))
                button.bind("<Return>",lambda e:(e.widget.invoke(),"break")[1])
        popup.update_idletasks()
        x=max(self.root.winfo_rootx(),min(event.x_root,self.root.winfo_rootx()+self.root.winfo_width()-popup.winfo_reqwidth()))
        y=max(self.root.winfo_rooty(),min(event.y_root,self.root.winfo_rooty()+self.root.winfo_height()-popup.winfo_reqheight()))
        popup.geometry(f"+{x}+{y}")

        def outside(e):
            if not (popup.winfo_rootx()<=e.x_root<popup.winfo_rootx()+popup.winfo_width()
                    and popup.winfo_rooty()<=e.y_root<popup.winfo_rooty()+popup.winfo_height()):
                self.close_chat_menu()
                return "break"

        def check_focus():
            if self.chat_menu is popup:
                focus=self.root.focus_get()
                if focus is None or not str(focus).startswith(str(popup)):
                    self.close_chat_menu()

        def move_focus(step):
            if not buttons:return "break"
            current=self.root.focus_get()
            idx=buttons.index(current) if current in buttons else 0
            buttons[(idx+step)%len(buttons)].focus_set()
            return "break"

        popup.bind("<Button-1>",outside)
        popup.bind("<Button-3>",outside)
        popup.bind("<Escape>",lambda _:(self.close_chat_menu(),self.tree.focus_set(),"break")[-1])
        popup.bind("<Up>",lambda _:move_focus(-1))
        popup.bind("<Down>",lambda _:move_focus(1))
        popup.bind("<FocusOut>",lambda _:self.root.after_idle(check_focus))
        popup.deiconify()
        popup.lift()
        popup.update_idletasks()
        try:
            popup.grab_set()
        except tk.TclError:
            # Keyboard/focus-out dismissal still works if the window manager
            # does not permit a local grab.
            pass
        buttons[0].focus_force()

    def copy_chat_shortcut(self,_=None):
        if not self.busy:self.copy_chat()
        return "break"

    def copy_all_shortcut(self,_=None):
        self.copy_all_destinations()
        return "break"

    def run(self,label,job,success,failure=None):
        if self.busy:
            return
        self.busy=True;self.update_buttons();self.set_status(label+"…",CYAN)
        self.future=self.executor.submit(job)
        def check():
            if not self.future.done():
                self.root.after(80,check);return
            future=self.future;self.future=None
            self.busy=False;self.update_buttons()
            try:
                result=future.result()
                success(result)
            except TelegramError as exc:
                self.set_status(str(exc),RED)
                if failure is not None:
                    failure(str(exc))
                else:
                    messagebox.showwarning("Telegram",str(exc),parent=self.root)
            except Exception:
                self.set_status("Operation failed. Please try again.",RED)
                if failure is not None:
                    failure("Operation failed. Please try again.")
                else:
                    messagebox.showerror("Arkadia Telegram App","Unexpected error. No token or raw response was logged.",parent=self.root)
        self.root.after(80,check)

    def prompt_token(self,title):
        return simpledialog.askstring(title,"Paste your Telegram BotFather token:",show="•",parent=self.root)

    def add_bot(self):
        token=self.prompt_token("Add Telegram bot")
        if not token:return
        self.validate_token(token,None)

    def update_token(self):
        bot=self.current()
        if not bot:return
        token=self.prompt_token("Update token")
        if not token:return
        self.validate_token(token,str(bot["info"]["id"]))

    def validate_token(self,token,expected):
        def job():
            client=TelegramClient(token);info=client.identity()
            if expected and str(info["id"])!=expected:
                raise TelegramError("That token belongs to a different bot. Use Add bot instead.")
            try:hook=client.webhook()
            except TelegramError:hook=None
            return info,hook
        def success(result):
            info,hook=result
            old=next((b for b in self.bots if b["info"]["id"]==info["id"]),None)
            if old:
                old.update(token=token.strip(),info=info,webhook=hook)
            else:
                self.bots.append({"token":token.strip(),"info":info,"webhook":hook,"chats":{}})
            saved=self.save();self.refresh_bot_list(str(info["id"]))
            if saved:self.set_status("Bot verified and encrypted locally.",GREEN)
            elif sys.platform!="win32":self.set_status("Bot verified; session only on this platform.",AMBER)
        self.run("Verifying bot token",job,success)

    def remove_bot(self):
        bot=self.current()
        if not bot:return
        if messagebox.askyesno("Remove saved bot",f"Remove {bot['info'].get('first_name','this bot')} and its saved chats from this app?\n\nThis does not delete or revoke the Telegram bot.",parent=self.root):
            self.bots.remove(bot);saved=self.save();self.refresh_bot_list()
            if saved:self.set_status("Saved bot removed locally.",GREEN)

    def refresh_info(self):
        bot=self.current()
        if not bot:return
        def job():
            c=TelegramClient(bot["token"]);return c.identity(),c.webhook()
        def success(result):
            bot.update(info=result[0],webhook=result[1]);saved=self.save();self.render()
            if saved:self.set_status("Bot information refreshed.",GREEN)
        self.run("Refreshing bot information",job,success)

    def discover(self):
        bot=self.current()
        if not bot:return
        if not messagebox.askyesno("Discover available chats",
              "This checks up to 100 pending Telegram updates without confirming them.\n\nTelegram does not provide a full membership list. If another application is polling this bot, discovery can conflict with it. Use Lookup chat instead for bots with active consumers or webhooks.\n\nContinue?",parent=self.root):
            return
        def job():return TelegramClient(bot["token"]).discover()
        def success(result):
            records,hook=result;bot["webhook"]=hook
            chats=bot.setdefault("chats",{})
            for record in records:chats[record["id"]]=merge_chat(chats.get(record["id"]),record)
            saved=self.save();self.render()
            if not saved and sys.platform=="win32":return
            self.set_status(f"Found {len(records)} chat(s) in pending updates." if records else "No pending chat updates. Send the bot a message, or use Lookup chat.",GREEN if records else AMBER)
        self.run("Discovering available destinations",job,success)

    def manual(self):
        bot=self.current()
        if not bot:return
        chat_id=simpledialog.askstring("Lookup chat","Enter numeric Chat ID or public @channel_username:",parent=self.root)
        if chat_id:self.lookup(bot,chat_id)

    def inspect(self):
        if self.busy:return
        bot=self.current();chat=self.current_chat()
        if bot and chat:self.lookup(bot,chat["id"])

    def lookup(self,bot,identifier):
        def job():return TelegramClient(bot["token"]).inspect_chat(identifier,bot["info"]["id"])
        def success(record):
            chats=bot.setdefault("chats",{})
            chats[record["id"]]=merge_chat(chats.get(record["id"]),record)
            saved=self.save()
            if self.current() is bot:self.chat_id=record["id"]
            self.render()
            if saved:self.set_status("Chat details retrieved.",GREEN)
        self.run("Retrieving chat details and bot permissions",job,success)

    def copy(self,value,label):
        self.root.clipboard_clear();self.root.clipboard_append(str(value));self.set_status(f"{label} copied.",GREEN)

    def copy_selected_id(self):
        if self.current_chat():self.copy_chat()
        else:self.copy_bot()

    def copy_bot(self):
        bot=self.current()
        if bot:self.copy(bot["info"]["id"],"Bot ID")

    def copy_username(self):
        item=self.current_chat() or (self.current() or {}).get("info",{})
        username=item.get("username")
        if username:self.copy("@"+username,"Username")
        else:self.set_status("This selection has no public username.",AMBER)

    def copy_chat(self):
        chat=self.current_chat()
        if chat:self.copy(chat["id"],"Chat ID")

    def copy_all_destinations(self):
        if self.busy or not self.current():
            return
        rows=[self.tree.item(row,"values") for row in self.tree.get_children()]
        if not rows:
            self.set_status("No destinations to copy.",AMBER)
            return
        self.copy(destination_table_text(rows),f"{len(rows)} destination{'s' if len(rows)!=1 else ''}")

    def compose_test_message(self,bot,chat):
        """Keep a single editable composer open for repeated test sends."""
        dialog=tk.Toplevel(self.root,bg=BG)
        dialog.withdraw()
        dialog.title("Send test notification")
        dialog.transient(self.root)
        dialog.minsize(560,360)
        sending=False

        def cancel(_=None):
            dialog.destroy()
            return "break"

        dialog.protocol("WM_DELETE_WINDOW",cancel)
        dialog.bind("<Escape>",cancel)
        container=tk.Frame(dialog,bg=BG)
        container.pack(fill="both",expand=True,padx=22,pady=20)
        self.label(container,"Send test notification",18,bold=True).pack(anchor="w")

        target=self.panel(container)
        target.pack(fill="x",pady=(14,16))
        info=bot["info"]
        sender=info.get("first_name") or info.get("username") or "Telegram bot"
        if info.get("username"):
            sender+="  ·  @"+info["username"]
        self.label(target,"FROM",9,MUTED,bold=True,bg=PANEL).pack(anchor="w",padx=12,pady=(10,2))
        self.label(target,sender,11,bg=PANEL,wraplength=500,justify="left").pack(fill="x",padx=12)
        self.label(target,"TO",9,MUTED,bold=True,bg=PANEL).pack(anchor="w",padx=12,pady=(10,2))
        self.label(target,chat["name"],12,CYAN,bold=True,bg=PANEL,wraplength=500,justify="left").pack(fill="x",padx=12)
        self.label(target,f"{chat['type'].capitalize()}  ·  Chat ID: {chat['id']}",10,MUTED,bg=PANEL).pack(anchor="w",padx=12,pady=(4,10))

        self.label(container,"Message",11,bold=True).pack(anchor="w",pady=(0,6))
        editor_frame=self.panel(container)
        editor_frame.pack(fill="both",expand=True)
        editor=tk.Text(editor_frame,bg=PANEL,fg=INK,insertbackground=CYAN,
                       selectbackground="#24464c",selectforeground=INK,
                       font=(FONT,11),relief="flat",borderwidth=0,highlightthickness=0,
                       wrap="word",width=50,height=5,padx=11,pady=10,undo=True)
        scrollbar=ttk.Scrollbar(editor_frame,orient="vertical",command=editor.yview,style="Dark.Vertical.TScrollbar")
        editor.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right",fill="y")
        editor.pack(side="left",fill="both",expand=True)
        editor.insert("1.0","✅ Arkadia Telegram App — test notification")
        count=self.label(container,"",9,MUTED)
        count.pack(anchor="e",pady=(5,10))
        delivery=self.label(container,"Ready to send.",10,MUTED,wraplength=520,justify="left")
        delivery.pack(fill="x",pady=(0,12))
        actions=tk.Frame(container,bg=BG)
        actions.pack(fill="x")

        def finish(text,color):
            nonlocal sending
            sending=False
            if dialog.winfo_exists():
                delivery.configure(text=text,fg=color)
                send.configure(text="Send message")
                update_count()

        def confirm():
            nonlocal sending
            message=editor.get("1.0","end-1c")
            if sending or self.busy or not message.strip() or len(message)>4096:
                return
            sending=True
            delivery.configure(text="Sending message…",fg=CYAN)
            send.configure(text="Sending…",state="disabled")
            self.send_test_message(bot,chat,message,
                lambda message_id:finish(f"Message sent successfully (ID {message_id}).",GREEN),
                lambda error:finish(error,RED))

        # Each activation sends once. Enter in the editor inserts a newline.
        send=ttk.Button(actions,text="Send message",command=confirm,style="Accent.TButton")
        send.pack(side="right")
        ttk.Button(actions,text="Close",command=cancel).pack(side="right",padx=(0,8))

        def update_count(_=None):
            message=editor.get("1.0","end-1c")
            valid=not sending and not self.busy and bool(message.strip()) and len(message)<=4096
            count.configure(text=f"{len(message):,} / 4,096 characters",fg=RED if len(message)>4096 else MUTED)
            send.configure(state="normal" if valid else "disabled")
            if editor.edit_modified():
                editor.edit_modified(False)

        editor.bind("<<Modified>>",update_count)
        update_count()
        dialog.update_idletasks()
        width=max(620,dialog.winfo_reqwidth())
        height=max(510,dialog.winfo_reqheight())
        x=self.root.winfo_rootx()+(self.root.winfo_width()-width)//2
        y=self.root.winfo_rooty()+(self.root.winfo_height()-height)//2
        dialog.geometry(f"{width}x{height}{x:+d}{y:+d}")
        dialog.deiconify()
        dialog.wait_visibility()
        dark_titlebar(dialog)
        dialog.grab_set()
        editor.focus_set()
        self.root.wait_window(dialog)

    def test_message(self):
        if self.busy:return
        bot=self.current();chat=self.current_chat()
        if not bot or not chat:return
        self.compose_test_message(bot,chat)

    def send_test_message(self,bot,chat,message,on_success,on_failure):
        if self.busy or not message or not message.strip() or len(message)>4096:return
        def job():return TelegramClient(bot["token"]).send(chat["id"],message)
        def success(message_id):
            self.set_status(f"Test message sent successfully (message ID {message_id}).",GREEN)
            on_success(message_id)
        self.run("Sending test notification",job,success,failure=on_failure)

    def forget_chat(self):
        bot=self.current();chat=self.current_chat()
        if bot and chat and messagebox.askyesno("Forget destination",f"Remove {chat['name']} from this local list?\nThe bot will not leave the Telegram chat.",parent=self.root):
            del bot["chats"][chat["id"]];saved=self.save();self.chat_id=None;self.render()
            if saved:self.set_status("Destination forgotten locally.",GREEN)

    def close(self):
        self.close_chat_menu()
        self.executor.shutdown(wait=False,cancel_futures=True)
        self.root.destroy()


def main():
    root=tk.Tk()
    if sys.platform=="win32":
        # Single instance protects against two windows overwriting the vault.
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]
        kernel.CreateMutexW.restype=wintypes.HANDLE
        ctypes.set_last_error(0)
        mutex=kernel.CreateMutexW(None,False,"Local\\ArkadiaTelegramApp")
        if not mutex or ctypes.get_last_error()==183:
            messagebox.showinfo("Arkadia Telegram App","The app is already running, or could not obtain its vault lock.",parent=root)
            root.destroy();return
    try:
        ArkadiaApp(root)
    except VaultError as exc:
        messagebox.showerror("Encrypted vault",str(exc),parent=root)
        root.destroy();return
    root.mainloop()


if __name__=="__main__":
    main()
