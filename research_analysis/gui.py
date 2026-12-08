"""Optional file-picker interface. No robot or API packages required."""
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

from analyze import analyze_session, export, load_settings, interview_sources


def main():
    window = tk.Tk()
    window.title("NAO Research Analyzer")
    window.geometry("780x370")
    frame = ttk.Frame(window, padding=22)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Robot session + optional post-study interview", font=("", 15, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 16))
    fields = {}
    specs = [("log", "Robot event log (optional)", False), ("interview", "Post-study interview TXT / ZIP", False),
             ("settings", "Custom coding settings (optional)", False), ("output", "Save results under", True)]
    for i, (key, label, folder) in enumerate(specs, 1):
        var = tk.StringVar()
        fields[key] = var
        ttk.Label(frame, text=label).grid(row=i, column=0, sticky="w", pady=7)
        ttk.Entry(frame, textvariable=var, width=43).grid(row=i, column=1, sticky="ew", padx=8)

        def browse(v=var, directory=folder, kind=key):
            selected = filedialog.askdirectory() if directory else filedialog.askopenfilename(
                filetypes=([("Event logs", "*.jsonl *.json"), ("All files", "*")] if kind == "log" else
                           [("Interviews", "*.txt *.zip"), ("All files", "*")] if kind == "interview" else
                           [("Settings", "*.json"), ("All files", "*")]))
            if selected:
                v.set(selected)

        ttk.Button(frame, text="Browse…", command=browse).grid(row=i, column=2)
    fields["output"].set(str(Path.home() / "NAO_Analysis"))
    status = tk.StringVar(value="Runs locally. Interview statements are kept separate from observed trial behavior.")

    def run():
        if not (fields["log"].get() or fields["interview"].get()) or not fields["output"].get():
            messagebox.showerror("Choose files", "Select a log or post-study interview, and an output parent folder.")
            return
        try:
            settings = load_settings(fields["settings"].get() or None)
            if fields["log"].get():
                results = [analyze_session(fields["log"].get(), fields["interview"].get() or None, settings)]
            else:
                results = [analyze_session(None, source, settings) for source in interview_sources(fields["interview"].get())]
            output = Path(fields["output"].get()) / datetime.now().strftime("analysis_%Y%m%d_%H%M%S_%f")
            report = export(results, output, settings)
            status.set(f"Saved results to {output}")
            webbrowser.open(report.resolve().as_uri())
            messagebox.showinfo("Analysis complete", f"Saved CSVs, analysis.json and report.html to:\n{output}\n\nReview matches.csv before using keyword counts as research codes.")
        except Exception as e:
            messagebox.showerror("Analysis stopped", str(e))

    ttk.Button(frame, text="Analyze and open report", command=run).grid(row=5, column=0, columnspan=3, pady=20)
    ttk.Label(frame, textvariable=status, wraplength=700).grid(row=6, column=0, columnspan=3, sticky="w")
    frame.columnconfigure(1, weight=1)
    window.mainloop()


if __name__ == "__main__":
    main()
