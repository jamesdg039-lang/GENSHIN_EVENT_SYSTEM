import csv
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

DB_NAME = "event_attendance.db"


class EventAttendanceApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Event Registration and Attendance System")
        self.root.geometry("1100x700")
        self.root.minsize(850, 550)
        self.db = sqlite3.connect(DB_NAME)
        self.db.row_factory = sqlite3.Row
        self.create_tables()
        self.selected_event_id = None
        self.event_options = {}
        self.build_ui()
        self.refresh_events()
        self.refresh_event_choices()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def create_tables(self):
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                event_date TEXT NOT NULL,
                venue TEXT NOT NULL,
                organizer TEXT
            );
            CREATE TABLE IF NOT EXISTS participants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id INTEGER NOT NULL,
                full_name TEXT NOT NULL,
                participant_id TEXT NOT NULL,
                email TEXT,
                contact TEXT,
                attendance TEXT NOT NULL DEFAULT 'Absent',
                registered_at TEXT NOT NULL,
                FOREIGN KEY(event_id) REFERENCES events(id),
                UNIQUE(event_id, participant_id)
            );
        """)
        self.db.commit()

    def build_ui(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Title.TLabel", font=("Segoe UI", 17, "bold"))
        style.configure("Treeview", rowheight=26)

        header = ttk.Frame(self.root, padding=14)
        header.pack(fill="x")
        ttk.Label(header, text="EVENT REGISTRATION & ATTENDANCE SYSTEM",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text="Manage events, register participants, and track attendance."
                  ).pack(anchor="w", pady=(4, 0))

        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        self.events_tab = ttk.Frame(self.tabs, padding=12)
        self.people_tab = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(self.events_tab, text="Events")
        self.tabs.add(self.people_tab, text="Registration & Attendance")
        self.build_events_tab()
        self.build_people_tab()
        self.status = tk.StringVar(value="Ready")
        ttk.Label(self.root, textvariable=self.status, relief="sunken",
                  anchor="w", padding=5).pack(fill="x", side="bottom")

    def build_events_tab(self):
        form = ttk.LabelFrame(self.events_tab, text="Create Event", padding=10)
        form.pack(fill="x")
        self.ev_name = tk.StringVar()
        self.ev_date = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        self.ev_venue = tk.StringVar()
        self.ev_organizer = tk.StringVar()
        fields = [
            ("Event name", self.ev_name), ("Date (YYYY-MM-DD)", self.ev_date),
            ("Venue", self.ev_venue), ("Organizer", self.ev_organizer)
        ]
        for i, (label, var) in enumerate(fields):
            cell = ttk.Frame(form)
            cell.grid(row=i // 2, column=i % 2, sticky="ew", padx=7, pady=5)
            ttk.Label(cell, text=label).pack(anchor="w")
            ttk.Entry(cell, textvariable=var).pack(fill="x", pady=(3, 0))
        form.columnconfigure(0, weight=1)
        form.columnconfigure(1, weight=1)
        ttk.Button(form, text="Create Event", command=self.add_event).grid(
            row=2, column=0, sticky="w", padx=7, pady=7)

        listing = ttk.LabelFrame(self.events_tab, text="Saved Events", padding=8)
        listing.pack(fill="both", expand=True, pady=(12, 0))
        cols = ("id", "name", "date", "venue", "organizer", "count")
        self.events_tree = ttk.Treeview(listing, columns=cols, show="headings")
        labels = ("ID", "Event Name", "Date", "Venue", "Organizer", "Participants")
        widths = (50, 250, 110, 190, 170, 100)
        for col, label, width in zip(cols, labels, widths):
            self.events_tree.heading(col, text=label)
            self.events_tree.column(col, width=width, anchor="w")
        self.events_tree.pack(fill="both", expand=True, side="left")
        scroll = ttk.Scrollbar(listing, orient="vertical", command=self.events_tree.yview)
        scroll.pack(side="right", fill="y")
        self.events_tree.configure(yscrollcommand=scroll.set)
        self.events_tree.bind("<<TreeviewSelect>>", self.choose_event_from_table)
        controls = ttk.Frame(self.events_tab)
        controls.pack(fill="x", pady=8)
        ttk.Button(controls, text="Delete Selected Event",
                   command=self.delete_event).pack(side="left")
        ttk.Button(controls, text="Refresh", command=self.refresh_events).pack(
            side="left", padx=7)

    def build_people_tab(self):
        choose = ttk.LabelFrame(self.people_tab, text="Select Event", padding=8)
        choose.pack(fill="x")
        self.event_var = tk.StringVar()
        self.event_combo = ttk.Combobox(choose, textvariable=self.event_var,
                                        state="readonly", width=55)
        self.event_combo.pack(side="left", padx=(0, 8))
        self.event_combo.bind("<<ComboboxSelected>>", self.on_event_change)
        ttk.Button(choose, text="Refresh Events",
                   command=self.refresh_event_choices).pack(side="left")

        form = ttk.LabelFrame(self.people_tab, text="Participant Registration", padding=9)
        form.pack(fill="x", pady=9)
        self.p_name = tk.StringVar()
        self.p_id = tk.StringVar()
        self.p_email = tk.StringVar()
        self.p_contact = tk.StringVar()
        fields = [
            ("Full name", self.p_name), ("Participant / Student ID", self.p_id),
            ("Email (optional)", self.p_email), ("Contact (optional)", self.p_contact)
        ]
        for i, (label, var) in enumerate(fields):
            cell = ttk.Frame(form)
            cell.grid(row=0, column=i, sticky="ew", padx=5, pady=4)
            ttk.Label(cell, text=label).pack(anchor="w")
            ttk.Entry(cell, textvariable=var).pack(fill="x", pady=(3, 0))
            form.columnconfigure(i, weight=1)
        ttk.Button(form, text="Register Participant",
                   command=self.add_participant).grid(row=1, column=0, sticky="w",
                                                       padx=5, pady=7)
        ttk.Button(form, text="Clear Form",
                   command=self.clear_form).grid(row=1, column=1, sticky="w",
                                                 padx=5, pady=7)

        search = ttk.Frame(self.people_tab)
        search.pack(fill="x", pady=(0, 7))
        ttk.Label(search, text="Search name or ID:").pack(side="left")
        self.search_var = tk.StringVar()
        entry = ttk.Entry(search, textvariable=self.search_var, width=30)
        entry.pack(side="left", padx=7)
        entry.bind("<KeyRelease>", lambda event: self.load_people())
        ttk.Button(search, text="Clear Search", command=self.clear_search).pack(side="left")

        table = ttk.Frame(self.people_tab)
        table.pack(fill="both", expand=True)
        cols = ("id", "name", "pid", "email", "contact", "attendance", "registered")
        self.people_tree = ttk.Treeview(table, columns=cols, show="headings")
        labels = ("ID", "Participant", "Participant ID", "Email", "Contact",
                  "Attendance", "Registered At")
        widths = (45, 170, 135, 175, 110, 95, 140)
        for col, label, width in zip(cols, labels, widths):
            self.people_tree.heading(col, text=label)
            self.people_tree.column(col, width=width, anchor="w")
        self.people_tree.pack(fill="both", expand=True, side="left")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.people_tree.yview)
        scroll.pack(side="right", fill="y")
        self.people_tree.configure(yscrollcommand=scroll.set)

        actions = ttk.Frame(self.people_tab)
        actions.pack(fill="x", pady=8)
        ttk.Button(actions, text="Mark Present",
                   command=lambda: self.set_attendance("Present")).pack(side="left")
        ttk.Button(actions, text="Mark Absent",
                   command=lambda: self.set_attendance("Absent")).pack(side="left", padx=6)
        ttk.Button(actions, text="Delete Participant",
                   command=self.delete_participant).pack(side="left")
        ttk.Button(actions, text="Export CSV", command=self.export_csv).pack(side="right")
        self.summary = tk.StringVar(value="Registered: 0 | Present: 0 | Absent: 0")
        ttk.Label(self.people_tab, textvariable=self.summary,
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")

    def add_event(self):
        name, date_text = self.ev_name.get().strip(), self.ev_date.get().strip()
        venue, organizer = self.ev_venue.get().strip(), self.ev_organizer.get().strip()
        if not name or not date_text or not venue:
            messagebox.showwarning("Missing Information",
                                   "Event name, date, and venue are required.")
            return
        try:
            datetime.strptime(date_text, "%Y-%m-%d")
        except ValueError:
            messagebox.showerror("Invalid Date", "Enter date as YYYY-MM-DD.")
            return
        self.db.execute(
            "INSERT INTO events(name,event_date,venue,organizer) VALUES(?,?,?,?)",
            (name, date_text, venue, organizer))
        self.db.commit() 
        self.ev_name.set("")
        self.ev_venue.set("")
        self.ev_organizer.set("")
        self.refresh_events()
        self.refresh_event_choices()
        self.status.set(f"Created event: {name}")

    def refresh_events(self):
        for item in self.events_tree.get_children():
            self.events_tree.delete(item)
        rows = self.db.execute("""
            SELECT e.id,e.name,e.event_date,e.venue,e.organizer,COUNT(p.id) AS total
            FROM events e LEFT JOIN participants p ON p.event_id=e.id
            GROUP BY e.id ORDER BY e.event_date DESC,e.id DESC
        """).fetchall()
        for r in rows:
            self.events_tree.insert("", "end", values=(
                r["id"], r["name"], r["event_date"], r["venue"],
                r["organizer"], r["total"]))

    def refresh_event_choices(self):
        rows = self.db.execute(
            "SELECT id,name,event_date FROM events ORDER BY event_date DESC").fetchall()
        self.event_options = {
            f'{r["name"]} — {r["event_date"]} (ID: {r["id"]})': r["id"] for r in rows
        }
        options = list(self.event_options)
        self.event_combo["values"] = options
        if self.event_var.get() not in self.event_options:
            self.event_var.set(options[0] if options else "")
        self.selected_event_id = self.event_options.get(self.event_var.get())
        self.load_people()

    def on_event_change(self, _event=None):
        self.selected_event_id = self.event_options.get(self.event_var.get())
        self.load_people()

    def choose_event_from_table(self, _event=None):
        selection = self.events_tree.selection()
        if not selection:
            return
        event_id = int(self.events_tree.item(selection[0], "values")[0])
        for label, value in self.event_options.items():
            if value == event_id:
                self.event_var.set(label)
                self.selected_event_id = event_id
                self.tabs.select(self.people_tab)
                self.load_people()
                return

    def add_participant(self):
        if self.selected_event_id is None:
            messagebox.showwarning("No Event", "Create or select an event first.")
            return
        name, pid = self.p_name.get().strip(), self.p_id.get().strip()
        email, contact = self.p_email.get().strip(), self.p_contact.get().strip()
        if not name or not pid:
            messagebox.showwarning("Missing Information",
                                   "Participant name and ID are required.")
            return
        try:
            self.db.execute("""
                INSERT INTO participants
                (event_id,full_name,participant_id,email,contact,attendance,registered_at)
                VALUES(?,?,?,?,?,'Absent',?)
            """, (self.selected_event_id, name, pid, email, contact,
                  datetime.now().strftime("%Y-%m-%d %H:%M")))
            self.db.commit()
            self.clear_form()
            self.load_people()
            self.refresh_events()
            self.status.set(f"Registered {name}.")
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate ID",
                                 "This participant ID is already registered for this event.")

    def load_people(self):
        if not hasattr(self, "people_tree"):
            return
        for item in self.people_tree.get_children():
            self.people_tree.delete(item)
        if self.selected_event_id is None:
            self.summary.set("Registered: 0 | Present: 0 | Absent: 0")
            return
        term = self.search_var.get().strip()
        rows = self.db.execute("""
            SELECT id,full_name,participant_id,email,contact,attendance,registered_at
            FROM participants
            WHERE event_id=? AND (full_name LIKE ? OR participant_id LIKE ?)
            ORDER BY full_name COLLATE NOCASE
        """, (self.selected_event_id, f"%{term}%", f"%{term}%")).fetchall()
        for r in rows:
            self.people_tree.insert("", "end", values=(
                r["id"], r["full_name"], r["participant_id"], r["email"],
                r["contact"], r["attendance"], r["registered_at"]))
        counts = self.db.execute("""
            SELECT COUNT(*) AS total,
            SUM(CASE WHEN attendance='Present' THEN 1 ELSE 0 END) AS present
            FROM participants WHERE event_id=?
        """, (self.selected_event_id,)).fetchone()
        total, present = counts["total"] or 0, counts["present"] or 0
        self.summary.set(f"Registered: {total} | Present: {present} | Absent: {total-present}")

    def set_attendance(self, status):
        selection = self.people_tree.selection()
        if not selection:
            messagebox.showinfo("Select Participant", "Select a participant first.")
            return
        pid = int(self.people_tree.item(selection[0], "values")[0])
        self.db.execute("UPDATE participants SET attendance=? WHERE id=?",
                        (status, pid))
        self.db.commit()
        self.load_people()
        self.status.set(f"Attendance updated to {status}.")

    def delete_participant(self):
        selection = self.people_tree.selection()
        if not selection:
            messagebox.showinfo("Select Participant", "Select a participant first.")
            return
        values = self.people_tree.item(selection[0], "values")
        if not messagebox.askyesno("Confirm", f"Delete registration for {values[1]}?"):
            return
        self.db.execute("DELETE FROM participants WHERE id=?", (int(values[0]),))
        self.db.commit()
        self.load_people()
        self.refresh_events()

    def delete_event(self):
        selection = self.events_tree.selection()
        if not selection:
            messagebox.showinfo("Select Event", "Select an event first.")
            return
        values = self.events_tree.item(selection[0], "values")
        event_id, name = int(values[0]), values[1]
        if not messagebox.askyesno(
            "Confirm", f"Delete '{name}' and all its participant records?"):
            return
        self.db.execute("DELETE FROM participants WHERE event_id=?", (event_id,))
        self.db.execute("DELETE FROM events WHERE id=?", (event_id,))
        self.db.commit()
        self.selected_event_id = None
        self.refresh_events()
        self.refresh_event_choices()
        self.status.set(f"Deleted event: {name}")

    def clear_form(self):
        for var in (self.p_name, self.p_id, self.p_email, self.p_contact):
            var.set("")

    def clear_search(self):
        self.search_var.set("")
        self.load_people()

    def export_csv(self):
        if self.selected_event_id is None:
            messagebox.showwarning("No Event", "Select an event first.")
            return
        event = self.db.execute("SELECT name,event_date FROM events WHERE id=?",
                                (self.selected_event_id,)).fetchone()
        rows = self.db.execute("""
            SELECT full_name,participant_id,email,contact,attendance,registered_at
            FROM participants WHERE event_id=? ORDER BY full_name COLLATE NOCASE
        """, (self.selected_event_id,)).fetchall()
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_"
                            for c in event["name"])
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", initialfile=f"{safe_name}_attendance.csv",
            filetypes=[("CSV files", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(["Event", event["name"]])
                writer.writerow(["Date", event["event_date"]])
                writer.writerow([])
                writer.writerow(["Full Name", "Participant ID", "Email", "Contact",
                                 "Attendance", "Registered At"])
                writer.writerows([tuple(r) for r in rows])
            messagebox.showinfo("Export Complete", f"Saved CSV file:\n{path}")
            self.status.set("CSV export completed.")
        except OSError as error:
            messagebox.showerror("Export Error", str(error))

    def close(self):
        self.db.close()
        self.root.destroy()


def main():
    root = tk.Tk()
    EventAttendanceApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
