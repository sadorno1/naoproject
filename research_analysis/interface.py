"""Accessible desktop interface using only Tkinter."""
from datetime import datetime
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import tkinter.font as fonts
import webbrowser
from analyze import analyze_session, export, load_settings, interview_sources


def main():
    window = tk.Tk()
    window.title("NAO Research Analyzer")
    window.geometry("920x710")
    window.minsize(760, 620)
    bg, ink, muted = "#F1F5F9", "#172B42", "#455A70"
    window.configure(background=bg)
    family = "Segoe UI" if sys.platform == "win32" else "Helvetica"
    for name in ("TkDefaultFont", "TkTextFont"):
        fonts.nametofont(name).configure(family=family, size=11)
    style = ttk.Style(window)
    style.theme_use("clam")
    style.configure("TFrame", background=bg)
    style.configure("Card.TFrame", background="white")
    style.configure("TLabel", background=bg, foreground=ink, font=(family, 11))
    style.configure("Title.TLabel", font=(family, 25, "bold"))
    style.configure("Subtitle.TLabel", foreground=muted)
    style.configure("Card.TLabel", background="white", font=(family, 12, "bold"))
    style.configure("Hint.TLabel", background="white", foreground=muted, font=(family, 10))
    style.configure("TEntry", padding=9, fieldbackground="white", foreground=ink, bordercolor="#AAB8CA")
    style.configure("TButton", padding=(15, 9), background="#E8EFF9", foreground=ink, font=(family, 11))
    style.map("TButton", background=[("active", "#D6E4FA")])
    style.configure("Primary.TButton", background="#205AC8", foreground="white", font=(family, 12, "bold"), padding=(24, 12))
    style.map("Primary.TButton", background=[("active", "#17469E"), ("disabled", "#798DA9")])
    style.configure("TCheckbutton", background=bg, foreground=ink, font=(family, 11))
    canvas = tk.Canvas(window, background=bg, highlightthickness=0)
    scroll = ttk.Scrollbar(window, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    frame = ttk.Frame(canvas, padding=(30, 24))
    surface = canvas.create_window((0, 0), window=frame, anchor="nw")
    frame.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(surface, width=e.width))
    frame.columnconfigure(0, weight=1)
    ttk.Label(frame, text="NAO Research Analyzer", style="Title.TLabel").grid(row=0, column=0, sticky="w")
    ttk.Label(frame, text="Choose a robot log, a post-study interview, or both.", style="Subtitle.TLabel").grid(row=1, column=0, sticky="w", pady=(7, 20))
    card = ttk.Frame(frame, style="Card.TFrame", padding=22)
    card.grid(row=2, column=0, sticky="ew")
    card.columnconfigure(0, weight=1)
    fields = {}

    def field(parent, key, label, hint, row, directory=False):
        var = tk.StringVar()
        fields[key] = var
        ttk.Label(parent, text=label, style="Card.TLabel").grid(row=row, column=0, columnspan=2, sticky="w")
        ttk.Label(parent, text=hint, style="Hint.TLabel", wraplength=650).grid(row=row+1, column=0, columnspan=2, sticky="w", pady=(3, 8))
        entry = ttk.Entry(parent, textvariable=var)
        entry.grid(row=row+2, column=0, sticky="ew", padx=(0, 12), pady=(0, 20))

        def browse():
            types = [("Event logs", "*.jsonl *.json")] if key == "log" else [("Interviews", "*.txt *.zip")] if key == "interview" else [("Coding settings", "*.json")]
            selected = filedialog.askdirectory(parent=window) if directory else filedialog.askopenfilename(parent=window, filetypes=types + [("All files", "*")])
            if selected:
                var.set(selected)
                entry.xview_moveto(1)
        ttk.Button(parent, text="Choose folder…" if directory else "Choose file…", command=browse).grid(row=row+2, column=1, sticky="n")
        return entry

    first = field(card, "log", "Robot session log", "Optional · JSON or JSONL file containing recorded trial behavior.", 0)
    field(card, "interview", "Post-study interview", "Optional · Speaker-labeled text or a ZIP containing several interviews.", 3)
    field(card, "output", "Results folder", "Each run creates a dated folder. Your previous results are kept.", 6, True)
    fields["output"].set(str(Path.home() / "NAO_Analysis"))
    advanced = tk.BooleanVar(value=False)
    extra = ttk.Frame(frame, style="Card.TFrame", padding=20)
    extra.columnconfigure(0, weight=1)
    field(extra, "settings", "Custom coding settings", "Optional · Adjust speaker aliases, phrases and keyword patterns.", 0)

    def toggle():
        extra.grid(row=4, column=0, sticky="ew", pady=(0, 12)) if advanced.get() else extra.grid_remove()
    ttk.Checkbutton(frame, text="Customize coding settings", variable=advanced, command=toggle).grid(row=3, column=0, sticky="w", pady=12)
    footer = ttk.Frame(frame)
    footer.grid(row=5, column=0, sticky="ew")
    footer.columnconfigure(0, weight=1)
    status = tk.StringVar(value="Ready. Select at least one source to begin.")
    ttk.Label(footer, textvariable=status, style="Subtitle.TLabel", wraplength=400).grid(row=0, column=0, sticky="w", padx=(0, 12))
    latest = [None]

    def open_report():
        if latest[0]:
            webbrowser.open(latest[0].resolve().as_uri())

    def run():
        if not (fields["log"].get() or fields["interview"].get()) or not fields["output"].get():
            messagebox.showerror("Choose your files", "Select a log or interview, and choose a results folder.", parent=window)
            return
        button.configure(state="disabled")
        status.set("Reading your files and preparing the report…")
        window.update_idletasks()
        try:
            settings = load_settings(fields["settings"].get() or None)
            results = ([analyze_session(fields["log"].get(), fields["interview"].get() or None, settings)] if fields["log"].get() else
                       [analyze_session(None, source, settings) for source in interview_sources(fields["interview"].get())])
            output = Path(fields["output"].get()) / datetime.now().strftime("analysis_%Y%m%d_%H%M%S_%f")
            latest[0] = export(results, output, settings)
            status.set(f"Done · {len(results)} record(s) analyzed. Your report and CSVs are saved.")
            reopen.configure(state="normal")
            open_report()
        except Exception as e:
            status.set("Could not finish. Check your selected files and try again.")
            messagebox.showerror("Analysis stopped", str(e), parent=window)
        finally:
            button.configure(state="normal")
    button = ttk.Button(footer, text="Analyze files →", style="Primary.TButton", command=run)
    button.grid(row=0, column=1, sticky="e")
    reopen = ttk.Button(footer, text="Open latest report", command=open_report, state="disabled")
    reopen.grid(row=1, column=1, sticky="e", pady=(8, 0))
    ttk.Label(frame, text="Runs on your computer. Trial observations and interview language stay separate.",
              style="Subtitle.TLabel", wraplength=740).grid(row=6, column=0, sticky="w", pady=(18, 8))
    first.focus_set()
    window.mainloop()
