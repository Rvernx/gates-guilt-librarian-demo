"""Novel Studio | Salt Sea writing desk."""
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
from concurrent.futures import ThreadPoolExecutor
from librarian_v2 import research


class Studio:
    def __init__(self, root):
        self.root = root
        root.title("Novel Studio  |  Salt Sea")
        root.geometry("940x680")
        self.pool = ThreadPoolExecutor(max_workers=1)
        panes = ttk.Panedwindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=18, pady=16)
        self.body = ttk.Frame(panes, padding=10)
        panes.add(self.body, weight=1)
        ttk.Label(self.body, text="Draft", font=("Georgia", 18)).pack(anchor="w")
        self.box("The ferry drifted past the last garden.", height=20)
        ttk.Label(self.body, text="Session only  |  Copy your writing before closing").pack()
        self.body = ttk.Frame(panes, padding=10)
        panes.add(self.body, weight=1)
        ttk.Label(self.body, text="Librarian V2", font=("Georgia", 18)).pack(anchor="w")
        self.question = self.entry("Ask the archive", "Who is Vela Moss?")
        self.question.bind("<Return>", lambda event: self.search())
        self.buttons = self.row(("Quick Answer", self.search),
                                ("AI Explanation", lambda: self.search(True)))
        self.output = self.box(height=12)
        self.output.configure(state="disabled")
        self.pending = None

    def row(self,*actions):
        row=ttk.Frame(self.body)
        row.pack(fill='x',pady=3)
        for label,fn in actions:
            ttk.Button(row,text=label,command=fn).pack(side='left',padx=2)
        return row

    def entry(self,label,value=''):
        row=self.row()
        ttk.Label(row,text=label,width=19).pack(side='left')
        e=ttk.Entry(row)
        e.insert(0,value)
        e.pack(fill='x',expand=True)
        return e

    def box(self,value='',height=8,expand=True,parent=None):
        b=ScrolledText(parent or self.body,wrap='word',font=('Segoe UI',11),undo=True,height=height,width=30)
        b.pack(fill='both',expand=expand,pady=4)
        b.insert('1.0',value)
        return b

    def show(self,b,text):
        if b.winfo_exists():
            b.delete('1.0','end')
            b.insert('1.0',text)


    def display(self, text):
        self.output.configure(state="normal")
        self.show(self.output, text)
        self.output.configure(state="disabled")

    def search(self, ai=False):
        question = self.question.get().strip()
        if not question or self.pending:
            return
        self.display("Checking sources...")
        self.pending = self.pool.submit(research, question, ai)
        self.root.after(40, self.poll)

    def poll(self):
        if not self.pending.done():
            self.root.after(40, self.poll)
            return
        try:
            text, hits = self.pending.result()
            sources = [f"[{h['id']}] {h['path']}  line {h['first']}\n{h['raw']}" for h in hits]
            self.display("\n\n".join([text, *sources]))
        except Exception as error:
            self.display(str(error))
        finally:
            self.pending = None


if __name__ == "__main__":
    root = tk.Tk()
    Studio(root)
    root.mainloop()
