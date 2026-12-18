import tkinter as tk
from tkinter import ttk, messagebox
import mysql.connector
from mysql.connector import Error
import math
import statistics
import csv
from tkinter import filedialog


import ctypes


def enable_windows_dpi_awareness():
    """Ask Windows to render this app at the display's native DPI.

    This must run before creating the Tk root window. It prevents Windows
    from bitmap-stretching the whole Tkinter window on scaled displays.
    Safe to call on non-Windows platforms.
    """
    if __import__("sys").platform != "win32":
        return

    try:
        # Per-monitor DPI awareness V2 (Windows 10 1703 and newer).
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except (AttributeError, OSError):
        pass

    try:
        # Per-monitor DPI awareness (Windows 8.1+).
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except (AttributeError, OSError):
        pass

    try:
        # System-DPI-aware fallback for older Windows versions.
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass



# =========================================================
# DATABASE CONFIGURATION
# Change these values if your MySQL credentials are different.
# =========================================================
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "vraj"
}

DATABASE_NAME = "StudentAnalysis"


def get_connection():
    """Connect to the StudentAnalysis database."""
    return mysql.connector.connect(
        **DB_CONFIG,
        database=DATABASE_NAME
    )


def initialize_database():
    """Create tables and safely migrate existing student records."""
    connection = mysql.connector.connect(**DB_CONFIG)
    cursor = connection.cursor()
    cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DATABASE_NAME}")
    cursor.close()
    connection.close()

    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Branches (
            branch_id INT AUTO_INCREMENT PRIMARY KEY,
            branch_name VARCHAR(100) NOT NULL UNIQUE
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Classes (
            class_id INT AUTO_INCREMENT PRIMARY KEY,
            branch_id INT NOT NULL,
            class_name VARCHAR(100) NOT NULL,
            UNIQUE KEY unique_class_per_branch (branch_id, class_name),
            CONSTRAINT fk_class_branch FOREIGN KEY (branch_id)
                REFERENCES Branches(branch_id) ON DELETE CASCADE
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS StudentData (
            enrollment_no VARCHAR(20) PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            mid_sem DECIMAL(5,2) NOT NULL,
            end_sem DECIMAL(5,2) NOT NULL
        )
    """)
    # Separate grade records keep GTU letter grades intact without changing
    # the numeric-marks workflow or overwriting existing student records.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS GradeData (
            enrollment_no VARCHAR(20) PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            mid_grade VARCHAR(4) NOT NULL,
            end_grade VARCHAR(4) NOT NULL,
            class_id INT NOT NULL,
            CONSTRAINT fk_grade_class FOREIGN KEY (class_id)
                REFERENCES Classes(class_id) ON DELETE RESTRICT
        )
    """)
    cursor.execute("SHOW COLUMNS FROM StudentData LIKE 'class_id'")
    if not cursor.fetchone():
        cursor.execute("ALTER TABLE StudentData ADD COLUMN class_id INT NULL")

    # Preserve records created in earlier versions by placing them in a default class.
    cursor.execute("INSERT IGNORE INTO Branches (branch_name) VALUES ('Unassigned')")
    cursor.execute("SELECT branch_id FROM Branches WHERE branch_name = 'Unassigned'")
    unassigned_branch_id = cursor.fetchone()[0]
    cursor.execute("""
        INSERT IGNORE INTO Classes (branch_id, class_name)
        VALUES (%s, 'Unassigned')
    """, (unassigned_branch_id,))
    cursor.execute("""
        SELECT class_id FROM Classes
        WHERE branch_id = %s AND class_name = 'Unassigned'
    """, (unassigned_branch_id,))
    unassigned_class_id = cursor.fetchone()[0]
    cursor.execute("UPDATE StudentData SET class_id = %s WHERE class_id IS NULL", (unassigned_class_id,))

    cursor.execute("SHOW INDEX FROM StudentData WHERE Key_name = 'fk_student_class'")
    if not cursor.fetchone():
        cursor.execute("""
            ALTER TABLE StudentData
            ADD CONSTRAINT fk_student_class FOREIGN KEY (class_id)
            REFERENCES Classes(class_id) ON DELETE RESTRICT
        """)
    connection.commit()
    cursor.close()
    connection.close()


class StudentAnalysisApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Student Performance Analysis System")
        self.root.geometry("1280x800")
        self.root.minsize(1100, 700)
        self.root.configure(bg="#F3F6FB")

        self.colors = {
            "navy": "#172554",
            "navy_light": "#233876",
            "blue": "#3B82F6",
            "teal": "#0F9D91",
            "purple": "#805AD5",
            "orange": "#E99535",
            "background": "#F3F6FB",
            "white": "#FFFFFF",
            "text": "#1F2937",
            "muted": "#64748B",
            "border": "#E2E8F0",
            "danger": "#DC5454",
            "green": "#16845B"
        }

        self.selected_class_id = None
        self.setup_styles()
        self.build_layout()
        self.show_dashboard()

    # -------------------- STYLES --------------------

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure(
            "Treeview",
            background="white",
            foreground=self.colors["text"],
            rowheight=34,
            fieldbackground="white",
            font=("Segoe UI", 10),
            borderwidth=0
        )
        style.configure(
            "Treeview.Heading",
            background="#EAF0F8",
            foreground=self.colors["navy"],
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padding=(8, 10)
        )
        style.map(
            "Treeview",
            background=[("selected", "#DBEAFE")],
            foreground=[("selected", self.colors["navy"])]
        )

    # -------------------- MAIN LAYOUT --------------------

    def build_layout(self):
        self.sidebar = tk.Frame(
            self.root, bg=self.colors["navy"], width=270
        )
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        brand = tk.Frame(self.sidebar, bg=self.colors["navy"])
        brand.pack(fill="x", padx=22, pady=(28, 34))

        tk.Label(
            brand, text="STUDENT", bg=self.colors["navy"],
            fg="white", font=("Segoe UI", 19, "bold")
        ).pack(anchor="w")
        tk.Label(
            brand, text="PERFORMANCE SYSTEM", bg=self.colors["navy"],
            fg="#AFC2EA", font=("Segoe UI", 8, "bold")
        ).pack(anchor="w", pady=(2, 0))

        self.nav_buttons = {}
        self.nav_button("▦", "Dashboard", self.show_dashboard, page="Dashboard", active=True)
        self.nav_button("▤", "Student Records", self.show_students, page="Student Records")
        self.nav_button("▥", "Statistical Analysis", self.show_analysis, page="Statistical Analysis")
        self.nav_button("▣", "Branches & Classes", self.show_structure, page="Branches & Classes")

        tk.Frame(self.sidebar, bg="#344477", height=1).pack(
            fill="x", padx=20, pady=22
        )

        tk.Label(
            self.sidebar, text="ACADEMIC ANALYTICS",
            bg=self.colors["navy"], fg="#91A5D1",
            font=("Segoe UI", 8, "bold")
        ).pack(anchor="w", padx=23, pady=(0, 12))


        self.sidebar_bottom = tk.Frame(self.sidebar, bg=self.colors["navy"])
        self.sidebar_bottom.pack(side="bottom", fill="x", padx=22, pady=22)
        tk.Label(
            self.sidebar_bottom, text="Connected database",
            bg=self.colors["navy"], fg="#91A5D1",
            font=("Segoe UI", 8)
        ).pack(anchor="w")
        tk.Label(
            self.sidebar_bottom, text=DATABASE_NAME,
            bg=self.colors["navy"], fg="white",
            font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", pady=(3, 0))

        self.content = tk.Frame(self.root, bg=self.colors["background"])
        self.content.pack(side="left", fill="both", expand=True)

        self.header = tk.Frame(self.content, bg="white", height=76)
        self.header.pack(fill="x")
        self.header.pack_propagate(False)

        self.page_title = tk.Label(
            self.header, text="Dashboard", bg="white",
            fg=self.colors["navy"], font=("Segoe UI", 19, "bold")
        )
        self.page_title.pack(side="left", padx=30)

        tk.Label(
            self.header, text="MID-SEM  /  30     •     END-SEM  /  70",
            bg="white", fg=self.colors["muted"],
            font=("Segoe UI", 9, "bold")
        ).pack(side="right", padx=30)

        self.page = tk.Frame(self.content, bg=self.colors["background"])
        self.page.pack(fill="both", expand=True, padx=28, pady=24)

    def nav_button(self, symbol, label, command, page, active=False):
        button = tk.Button(
            self.sidebar,
            text=f"  {symbol}     {label}",
            command=command,
            anchor="w",
            bd=0,
            relief="flat",
            padx=18,
            pady=13,
            bg=self.colors["navy_light"] if active else self.colors["navy"],
            fg="white" if active else "#D5DDF0",
            activebackground=self.colors["navy_light"],
            activeforeground="white",
            font=("Segoe UI", 10, "bold"),
            cursor="hand2"
        )
        button.pack(fill="x", padx=12, pady=3)
        self.nav_buttons[page] = button

    def set_active_nav(self, active_page):
        for page, button in self.nav_buttons.items():
            is_active = page == active_page
            button.configure(
                bg=self.colors["navy_light"] if is_active else self.colors["navy"],
                fg="white" if is_active else "#D5DDF0"
            )

    def clear_page(self, title):
        for widget in self.page.winfo_children():
            widget.destroy()
        self.page_title.config(text=title)

    # -------------------- DATABASE HELPERS --------------------

    def fetch_students(self, search_text="", class_id=None):
        connection = get_connection()
        cursor = connection.cursor()
        conditions = []
        params = []
        if search_text:
            pattern = f"%{search_text}%"
            conditions.append("(enrollment_no LIKE %s OR name LIKE %s)")
            params.extend([pattern, pattern])
        if class_id is not None:
            conditions.append("class_id = %s")
            params.append(class_id)
        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        cursor.execute("SELECT enrollment_no, name, mid_sem, end_sem FROM StudentData" + where + " ORDER BY enrollment_no", tuple(params))
        rows = cursor.fetchall()
        cursor.close()
        connection.close()
        return rows

    def get_student_count(self):
        connection = get_connection()
        cursor = connection.cursor()
        cursor.execute("SELECT COUNT(*) FROM StudentData")
        count = cursor.fetchone()[0]
        cursor.close()
        connection.close()
        return count

    def fetch_branches(self):
        connection = get_connection()
        cursor = connection.cursor()
        cursor.execute("SELECT branch_id, branch_name FROM Branches ORDER BY branch_name")
        rows = cursor.fetchall()
        cursor.close(); connection.close()
        return rows

    def fetch_classes(self, branch_id=None):
        connection = get_connection()
        cursor = connection.cursor()
        if branch_id is None:
            cursor.execute("""SELECT c.class_id, c.class_name, b.branch_name
                              FROM Classes c JOIN Branches b ON c.branch_id=b.branch_id
                              ORDER BY b.branch_name, c.class_name""")
        else:
            cursor.execute("SELECT class_id, class_name FROM Classes WHERE branch_id=%s ORDER BY class_name", (branch_id,))
        rows = cursor.fetchall()
        cursor.close(); connection.close()
        return rows

    def fetch_student_class_id(self, enrollment):
        connection = get_connection(); cursor = connection.cursor()
        cursor.execute("SELECT class_id FROM StudentData WHERE enrollment_no=%s", (enrollment,))
        result = cursor.fetchone()
        cursor.close(); connection.close()
        return result[0] if result else None

    def show_structure(self):
        self.set_active_nav("Branches & Classes")
        self.clear_page("Branches & Classes")
        tk.Label(
            self.page,
            text="Add, rename, and remove academic branches and classes.",
            bg=self.colors["background"], fg=self.colors["muted"],
            font=("Segoe UI", 10)
        ).pack(anchor="w", pady=(0, 18))

        panel = tk.Frame(self.page, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
        panel.pack(fill="both", expand=True)
        top = tk.Frame(panel, bg="white")
        top.pack(fill="x", padx=20, pady=16)
        tk.Label(top, text="Academic Structure", bg="white", fg=self.colors["navy"],
                 font=("Segoe UI", 13, "bold")).pack(side="left")

        actions = tk.Frame(panel, bg="white")
        actions.pack(fill="x", padx=20, pady=(0, 12))
        tk.Button(actions, text="+ Add Branch", command=self.add_branch_dialog,
                  bg=self.colors["navy"], fg="white", bd=0, padx=13, pady=8).pack(side="left", padx=(0, 7))
        tk.Button(actions, text="+ Add Class", command=self.add_class_dialog,
                  bg="#E2EAF7", fg=self.colors["navy"], bd=0, padx=13, pady=8).pack(side="left", padx=7)
        tk.Button(actions, text="Edit Selected", command=lambda: self.edit_structure_selection(tree),
                  bg="#DCEAFE", fg=self.colors["navy"], bd=0, padx=13, pady=8).pack(side="right", padx=(7, 0))
        tk.Button(actions, text="Delete Selected", command=lambda: self.delete_structure_selection(tree),
                  bg="#FDE8E8", fg="#B42318", bd=0, padx=13, pady=8).pack(side="right", padx=7)

        columns = ("branch_id", "class_id", "branch", "class", "students")
        tree = ttk.Treeview(panel, columns=columns, show="headings", displaycolumns=("branch", "class", "students"), selectmode="browse")
        tree.heading("branch", text="BRANCH")
        tree.heading("class", text="CLASS / DIVISION")
        tree.heading("students", text="STUDENTS")
        tree.column("branch_id", width=0, stretch=False)
        tree.column("class_id", width=0, stretch=False)
        tree.column("branch", width=260, anchor="w")
        tree.column("class", width=260, anchor="w")
        tree.column("students", width=120, anchor="center")
        tree.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        tree.bind("<Double-1>", lambda event: self.edit_structure_selection(tree))

        try:
            connection = get_connection()
            cursor = connection.cursor()
            cursor.execute("SELECT branch_id, branch_name FROM Branches ORDER BY branch_name")
            branches = cursor.fetchall()
            for branch_id, branch_name in branches:
                cursor.execute("""SELECT c.class_id, c.class_name, COUNT(s.enrollment_no)
                                  FROM Classes c LEFT JOIN StudentData s ON s.class_id=c.class_id
                                  WHERE c.branch_id=%s
                                  GROUP BY c.class_id, c.class_name ORDER BY c.class_name""", (branch_id,))
                class_rows = cursor.fetchall()
                branch_total = sum(row[2] for row in class_rows)
                tree.insert("", "end", iid=f"branch_{branch_id}",
                            values=(branch_id, "", branch_name, "(All classes)", branch_total),
                            open=True)
                for class_id, class_name, student_count in class_rows:
                    tree.insert(f"branch_{branch_id}", "end", iid=f"class_{class_id}",
                                values=(branch_id, class_id, branch_name, class_name, student_count))
            cursor.close()
            connection.close()
        except Error as error:
            messagebox.showerror("Database Error", str(error))

    def edit_structure_selection(self, tree):
        selected = tree.selection()
        if not selected:
            messagebox.showinfo("Select an item", "Select a branch or class row first.")
            return
        values = tree.item(selected[0], "values")
        branch_id, class_id, branch_name, class_name = values[:4]
        if selected[0].startswith("class_"):
            self.rename_structure_item("Rename Class", "Class name", "Classes", "class_id", class_id, class_name)
        else:
            self.rename_structure_item("Rename Branch", "Branch name", "Branches", "branch_id", branch_id, branch_name)

    def rename_structure_item(self, title, label, table, id_column, item_id, old_name):
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.geometry("500x280")
        dialog.minsize(420, 240)
        dialog.resizable(True, True)
        dialog.transient(self.root)
        dialog.grab_set()
        tk.Label(dialog, text=title, font=("Segoe UI", 15, "bold")).pack(anchor="w", padx=24, pady=(22, 10))
        tk.Label(dialog, text=label).pack(anchor="w", padx=24)
        entry = tk.Entry(dialog)
        entry.pack(fill="x", padx=24, pady=7)
        entry.insert(0, old_name)
        entry.focus_set()
        entry.selection_range(0, tk.END)

        def save():
            new_name = entry.get().strip()
            if not new_name:
                messagebox.showerror("Missing name", "Please enter a name.", parent=dialog)
                return
            try:
                con = get_connection()
                cur = con.cursor()
                cur.execute(f"UPDATE {table} SET {'class_name' if table == 'Classes' else 'branch_name'}=%s WHERE {id_column}=%s", (new_name, item_id))
                con.commit()
                cur.close()
                con.close()
                dialog.destroy()
                self.show_structure()
            except mysql.connector.IntegrityError:
                messagebox.showerror("Already exists", "That name is already used in this branch / database.", parent=dialog)
            except Error as error:
                messagebox.showerror("Database Error", str(error), parent=dialog)

        tk.Button(dialog, text="Save Changes", command=save, bg=self.colors["navy"], fg="white",
                  bd=0, padx=18, pady=8).pack(anchor="e", padx=24, pady=12)

    def delete_structure_selection(self, tree):
        selected = tree.selection()
        if not selected:
            messagebox.showinfo("Select an item", "Select a branch or class row first.")
            return
        values = tree.item(selected[0], "values")
        branch_id, class_id, branch_name, class_name = values[:4]

        if selected[0].startswith("class_"):
            connection = None
            try:
                connection = get_connection()
                cursor = connection.cursor()
                cursor.execute("SELECT COUNT(*) FROM StudentData WHERE class_id=%s", (class_id,))
                count = cursor.fetchone()[0]
                cursor.close()
                connection.close()
                if count:
                    messagebox.showwarning(
                        "Class contains students",
                        f"Cannot delete {class_name} because it contains {count} student(s). "
                        "Move or reassign those students first, then delete the class."
                    )
                    return
                if not messagebox.askyesno("Confirm deletion", f"Delete class '{class_name}' from '{branch_name}'?"):
                    return
                connection = get_connection()
                cursor = connection.cursor()
                cursor.execute("DELETE FROM Classes WHERE class_id=%s", (class_id,))
                connection.commit()
                cursor.close()
                connection.close()
            except Error as error:
                if connection:
                    connection.close()
                messagebox.showerror("Could not delete class", str(error))
                return
        else:
            if not messagebox.askyesno(
                "Confirm branch deletion",
                f"Delete branch '{branch_name}' and all its classes? This is only possible when no students are assigned to its classes."
            ):
                return
            try:
                connection = get_connection()
                cursor = connection.cursor()
                cursor.execute("DELETE FROM Branches WHERE branch_id=%s", (branch_id,))
                connection.commit()
                cursor.close()
                connection.close()
            except Error as error:
                if connection:
                    connection.close()
                messagebox.showerror(
                    "Could not delete branch",
                    "This branch still has students assigned to one or more of its classes. "
                    "Move or reassign those students before deleting the branch.\n\n" + str(error)
                )
                return

        messagebox.showinfo("Deleted", "The selected academic item was deleted.")
        self.show_structure()

    def add_branch_dialog(self):
        self.simple_name_dialog("Add Branch", "Branch name", self.save_branch)

    def add_class_dialog(self):
        branches = self.fetch_branches()
        if not branches:
            messagebox.showwarning(
                "Add a branch first",
                "Create a branch before adding a class."
            )
            return

        # A larger dialog keeps the Save button visible on high-DPI displays.
        dialog = tk.Toplevel(self.root)
        dialog.title("Add Class")
        dialog.geometry("480x320")
        dialog.minsize(440, 300)
        dialog.resizable(True, True)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg="white")

        content = tk.Frame(dialog, bg="white")
        content.pack(fill="both", expand=True, padx=30, pady=24)

        tk.Label(
            content, text="Add Class / Division", bg="white",
            fg=self.colors["navy"], font=("Segoe UI", 16, "bold")
        ).pack(anchor="w", pady=(0, 22))

        tk.Label(
            content, text="Select branch", bg="white",
            fg=self.colors["text"], font=("Segoe UI", 10)
        ).pack(anchor="w")

        branch_map = {name: bid for bid, name in branches}
        branch_var = tk.StringVar(value=branches[0][1])
        branch_combo = ttk.Combobox(
            content, textvariable=branch_var,
            values=list(branch_map.keys()), state="readonly",
            font=("Segoe UI", 10)
        )
        branch_combo.pack(fill="x", pady=(7, 18), ipady=4)

        tk.Label(
            content, text="Class name (e.g. Class A, Semester 3)",
            bg="white", fg=self.colors["text"],
            font=("Segoe UI", 10)
        ).pack(anchor="w")

        entry = tk.Entry(content, font=("Segoe UI", 11), relief="solid", bd=1)
        entry.pack(fill="x", pady=(7, 20), ipady=6)

        def save():
            name = entry.get().strip()
            selected_branch = branch_var.get()
            if not name:
                messagebox.showerror(
                    "Missing name", "Enter a class name.", parent=dialog
                )
                entry.focus_set()
                return
            if selected_branch not in branch_map:
                messagebox.showerror(
                    "Select a branch", "Please select a valid branch.", parent=dialog
                )
                return

            connection = None
            cursor = None
            try:
                connection = get_connection()
                cursor = connection.cursor()
                cursor.execute(
                    "INSERT INTO Classes (branch_id, class_name) VALUES (%s, %s)",
                    (branch_map[selected_branch], name)
                )
                connection.commit()
            except mysql.connector.IntegrityError:
                messagebox.showerror(
                    "Already exists",
                    "That class already exists in this branch.",
                    parent=dialog
                )
                return
            except Error as error:
                messagebox.showerror("Database Error", str(error), parent=dialog)
                return
            finally:
                if cursor:
                    cursor.close()
                if connection:
                    connection.close()

            dialog.grab_release()
            dialog.destroy()
            self.show_structure()

        button_row = tk.Frame(content, bg="white")
        button_row.pack(fill="x", side="bottom", pady=(8, 0))
        tk.Button(
            button_row, text="Cancel", command=dialog.destroy,
            bg="#EEF2F7", fg=self.colors["navy"], bd=0,
            padx=20, pady=10, cursor="hand2"
        ).pack(side="right", padx=(8, 0))
        tk.Button(
            button_row, text="Save Class", command=save,
            bg=self.colors["navy"], fg="white", bd=0,
            padx=22, pady=10, cursor="hand2"
        ).pack(side="right")

        entry.focus_set()
        dialog.bind("<Return>", lambda _event: save())
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def simple_name_dialog(self, title, label, callback):
        dialog=tk.Toplevel(self.root); dialog.title(title); dialog.geometry("460x240"); dialog.minsize(380, 200); dialog.resizable(True, True); dialog.transient(self.root); dialog.grab_set()
        tk.Label(dialog,text=title,font=("Segoe UI",15,"bold")).pack(anchor="w",padx=24,pady=(22,10))
        tk.Label(dialog,text=label).pack(anchor="w",padx=24)
        entry=tk.Entry(dialog); entry.pack(fill="x",padx=24,pady=6); entry.focus_set()
        def save():
            name=entry.get().strip()
            if not name: messagebox.showerror("Missing name","Please enter a name.",parent=dialog); return
            if callback(name): dialog.destroy(); self.show_structure()
        tk.Button(dialog,text="Save",command=save,bg=self.colors["navy"],fg="white",bd=0,padx=18,pady=7).pack(anchor="e",padx=24,pady=8)
        dialog.bind("<Return>", lambda _event: save())
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def save_branch(self, name):
        try:
            con=get_connection(); cur=con.cursor(); cur.execute("INSERT INTO Branches (branch_name) VALUES (%s)",(name,)); con.commit(); cur.close(); con.close(); return True
        except mysql.connector.IntegrityError: messagebox.showerror("Already exists","That branch already exists."); return False
        except Error as e: messagebox.showerror("Database Error",str(e)); return False

    # -------------------- DASHBOARD --------------------

    def show_dashboard(self):
        self.set_active_nav("Dashboard")
        self.clear_page("Dashboard")

        try:
            rows = self.fetch_students()
        except Error as error:
            messagebox.showerror("Database Error", str(error))
            return

        count = len(rows)
        averages = [
            float(row[2]) + float(row[3]) for row in rows
        ]
        average = sum(averages) / count if count else 0
        highest = max(averages) if averages else 0

        tk.Label(
            self.page, text="Welcome to your academic overview",
            bg=self.colors["background"], fg=self.colors["text"],
            font=("Segoe UI", 16, "bold")
        ).pack(anchor="w")

        tk.Label(
            self.page,
            text="A quick summary of student records and examination performance.",
            bg=self.colors["background"], fg=self.colors["muted"],
            font=("Segoe UI", 9)
        ).pack(anchor="w", pady=(4, 20))

        cards = tk.Frame(self.page, bg=self.colors["background"])
        cards.pack(fill="x")
        self.summary_card(cards, "TOTAL STUDENTS", str(count), "Registered records", self.colors["blue"])
        self.summary_card(cards, "CLASS AVERAGE", f"{average:.2f}/100", "Average combined marks", self.colors["teal"])
        self.summary_card(cards, "HIGHEST TOTAL", f"{highest:.2f}/100", "Highest combined marks", self.colors["purple"])

        section = tk.Frame(self.page, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
        section.pack(fill="both", expand=True, pady=(24, 0))

        top = tk.Frame(section, bg="white")
        top.pack(fill="x", padx=20, pady=18)
        tk.Label(
            top, text="Recent Student Records", bg="white",
            fg=self.colors["navy"], font=("Segoe UI", 12, "bold")
        ).pack(side="left")

        tk.Button(
            top, text="+  Add Student", command=self.add_student_dialog,
            bg=self.colors["navy"], fg="white", activebackground=self.colors["navy_light"],
            activeforeground="white", bd=0, padx=15, pady=8,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        ).pack(side="right")

        tree_frame = tk.Frame(section, bg="white")
        tree_frame.pack(fill="both", expand=True, padx=18, pady=(0, 18))
        tree = self.create_student_tree(tree_frame)
        for row in rows[:8]:
            self.insert_student_row(tree, row)

        if not rows:
            tk.Label(
                section, text="No student records yet. Select Add Student to get started.",
                bg="white", fg=self.colors["muted"],
                font=("Segoe UI", 10)
            ).pack(pady=(0, 18))

    def summary_card(self, parent, heading, value, note, accent):
        card = tk.Frame(
            parent, bg="white", highlightbackground=self.colors["border"],
            highlightthickness=1
        )
        card.pack(side="left", fill="both", expand=True, padx=(0, 14))
        tk.Frame(card, bg=accent, height=4).pack(fill="x")
        inner = tk.Frame(card, bg="white")
        inner.pack(fill="both", padx=18, pady=15)
        tk.Label(
            inner, text=heading, bg="white", fg=self.colors["muted"],
            font=("Segoe UI", 8, "bold")
        ).pack(anchor="w")
        tk.Label(
            inner, text=value, bg="white", fg=self.colors["navy"],
            font=("Segoe UI", 22, "bold")
        ).pack(anchor="w", pady=(7, 2))
        tk.Label(
            inner, text=note, bg="white", fg=self.colors["muted"],
            font=("Segoe UI", 8)
        ).pack(anchor="w")

    # -------------------- STUDENT TABLE --------------------

    def create_student_tree(self, parent):
        columns = ("enrollment", "name", "mid", "end", "total", "percentage")
        tree = ttk.Treeview(parent, columns=columns, show="headings", selectmode="extended")
        headings = {
            "enrollment": ("Enrollment Number", 155),
            "name": ("Student Name", 220),
            "mid": ("Mid-Sem / 30", 115),
            "end": ("End-Sem / 70", 115),
            "total": ("Total / 100", 110),
            "percentage": ("Percentage", 110)
        }
        for col, (heading, width) in headings.items():
            tree.heading(col, text=heading)
            tree.column(col, width=width, anchor="center")
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        return tree

    def insert_student_row(self, tree, row):
        enrollment, name, mid, end = row
        total = float(mid) + float(end)
        tree.insert("", "end", values=(
            enrollment, name, f"{float(mid):.2f}",
            f"{float(end):.2f}", f"{total:.2f}", f"{total:.2f}%"
        ))

    def show_students(self):
        self.set_active_nav("Student Records")
        self.clear_page("Student Records")

        toolbar = tk.Frame(self.page, bg=self.colors["background"])
        toolbar.pack(fill="x", pady=(0, 16))

        filter_row = tk.Frame(self.page, bg=self.colors["background"])
        filter_row.pack(fill="x", pady=(0, 10))
        tk.Label(filter_row, text="Filter class", bg=self.colors["background"], fg=self.colors["muted"], font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 8))
        class_rows = self.fetch_classes()
        class_labels = {"All classes": None}
        for cid, cname, bname in class_rows:
            class_labels[f"{bname} / {cname}"] = cid
        class_var = tk.StringVar(value="All classes")
        class_box = ttk.Combobox(filter_row, textvariable=class_var, values=list(class_labels), state="readonly", width=32)
        class_box.pack(side="left")
        search_var = tk.StringVar()
        sort_var = tk.StringVar(value="Enrollment number")
        order_var = tk.StringVar(value="Ascending")

        search_entry = tk.Entry(
            toolbar, textvariable=search_var, font=("Segoe UI", 10),
            bd=0, relief="flat", bg="white", fg=self.colors["text"],
            insertbackground=self.colors["text"]
        )
        search_entry.pack(side="left", fill="x", expand=True, ipady=11, padx=(0, 10))
        search_entry.insert(0, "")
        search_entry.bind("<KeyRelease>", lambda event: self.load_student_rows(tree, search_var.get(), class_id=class_labels[class_var.get()]))

        tk.Button(
            toolbar, text="Search", command=lambda: self.load_student_rows(tree, search_var.get(), class_id=class_labels[class_var.get()]),
            bg="#E2EAF7", fg=self.colors["navy"], bd=0, padx=18, pady=10,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        ).pack(side="left", padx=(0, 8))

        tk.Button(
            toolbar, text="+ Add Student", command=self.add_student_dialog,
            bg=self.colors["navy"], fg="white", bd=0, padx=16, pady=10,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        ).pack(side="left", padx=(0, 12))

        tk.Button(
            toolbar, text="Import Students", command=self.import_students_dialog,
            bg="#E7F5EF", fg=self.colors["green"], bd=0, padx=15, pady=10,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        ).pack(side="left", padx=(0, 8))

        tk.Button(
            toolbar, text="Import GTU Grade CSV", command=self.import_grade_csv_dialog,
            bg="#F1EAFE", fg=self.colors["purple"], bd=0, padx=13, pady=10,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        ).pack(side="left", padx=(0, 8))
        tk.Button(
            toolbar, text="Grade Analysis", command=self.show_grade_analysis,
            bg="#FFF4E5", fg="#9A5B00", bd=0, padx=13, pady=10,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        ).pack(side="left")

        sort_frame = tk.Frame(self.page, bg=self.colors["background"])
        sort_frame.pack(fill="x", pady=(0, 14))

        tk.Label(
            sort_frame, text="Sort by", bg=self.colors["background"],
            fg=self.colors["muted"], font=("Segoe UI", 9, "bold")
        ).pack(side="left", padx=(0, 8))

        sort_options = [
            "Enrollment number", "Student name", "Mid-sem marks",
            "End-sem marks", "Total marks", "Percentage"
        ]
        sort_box = ttk.Combobox(
            sort_frame, textvariable=sort_var, values=sort_options,
            state="readonly", width=20, font=("Segoe UI", 9)
        )
        sort_box.pack(side="left", padx=(0, 10))

        order_box = ttk.Combobox(
            sort_frame, textvariable=order_var,
            values=["Ascending", "Descending"],
            state="readonly", width=13, font=("Segoe UI", 9)
        )
        order_box.pack(side="left", padx=(0, 10))

        def apply_sort(*_):
            self.load_student_rows(
                tree, search_var.get(), sort_var.get(), order_var.get(), class_labels[class_var.get()]
            )

        sort_box.bind("<<ComboboxSelected>>", apply_sort)
        order_box.bind("<<ComboboxSelected>>", apply_sort)
        class_box.bind("<<ComboboxSelected>>", apply_sort)

        panel = tk.Frame(self.page, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
        panel.pack(fill="both", expand=True)

        panel_top = tk.Frame(panel, bg="white")
        panel_top.pack(fill="x", padx=18, pady=15)
        tk.Label(
            panel_top, text="All Students", bg="white",
            fg=self.colors["navy"], font=("Segoe UI", 12, "bold")
        ).pack(side="left")

        actions = tk.Frame(panel_top, bg="white")
        actions.pack(side="right")
        tk.Button(
            actions, text="View Student Stats", command=lambda: self.show_individual_stats(tree),
            bg="#E7F5EF", fg=self.colors["green"], bd=0, padx=12, pady=7,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        ).pack(side="left", padx=4)
        tk.Button(
            actions, text="Edit Selected", command=lambda: self.edit_selected(tree),
            bg="#E2EAF7", fg=self.colors["navy"], bd=0, padx=12, pady=7,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        ).pack(side="left", padx=4)
        tk.Button(
            actions, text="Delete Selected", command=lambda: self.delete_selected(tree),
            bg="#FCE8E8", fg=self.colors["danger"], bd=0, padx=12, pady=7,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        ).pack(side="left", padx=4)

        table_frame = tk.Frame(panel, bg="white")
        table_frame.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        tree = self.create_student_tree(table_frame)
        tree.bind("<Double-1>", lambda event: self.show_individual_stats(tree))
        self.load_student_rows(tree)

    def show_individual_stats(self, tree):
        selected = tree.selection()
        if not selected:
            return
        values = tree.item(selected[0], "values")
        enrollment, name = values[0], values[1]
        try:
            connection = get_connection()
            cursor = connection.cursor()
            cursor.execute("""SELECT s.mid_sem, s.end_sem, c.class_name, b.branch_name
                              FROM StudentData s JOIN Classes c ON s.class_id=c.class_id
                              JOIN Branches b ON c.branch_id=b.branch_id WHERE s.enrollment_no=%s""", (enrollment,))
            record = cursor.fetchone()
            cursor.close()
            connection.close()
            if not record:
                return

            mid, end, class_name, branch_name = float(record[0]), float(record[1]), record[2], record[3]
            mid_pct = mid / 30 * 100
            end_pct = end / 70 * 100
            total = mid + end

            dialog = tk.Toplevel(self.root)
            dialog.title("Student Performance")
            dialog.geometry("700x600")
            dialog.minsize(520, 440)
            dialog.resizable(True, True)
            dialog.configure(bg="white")
            dialog.transient(self.root)

            # Scrollable content prevents details from being clipped at higher DPI settings.
            outer = tk.Frame(dialog, bg="white")
            outer.pack(fill="both", expand=True)
            canvas = tk.Canvas(outer, bg="white", highlightthickness=0)
            scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
            canvas.configure(yscrollcommand=scrollbar.set)
            scrollbar.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)
            content = tk.Frame(canvas, bg="white")
            content_window = canvas.create_window((0, 0), window=content, anchor="nw")
            content.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
            canvas.bind("<Configure>", lambda event: canvas.itemconfigure(content_window, width=event.width))
            canvas.bind("<MouseWheel>", lambda event: canvas.yview_scroll(int(-event.delta / 120), "units"))
            content.bind("<MouseWheel>", lambda event: canvas.yview_scroll(int(-event.delta / 120), "units"))

            tk.Label(content, text=name, font=("Segoe UI", 18, "bold"), bg="white",
                     fg=self.colors["navy"], wraplength=500, justify="left").pack(
                         anchor="w", padx=28, pady=(24, 4))
            tk.Label(content, text=f"{enrollment}   •   {branch_name} / {class_name}",
                     font=("Segoe UI", 9), bg="white", fg=self.colors["muted"],
                     wraplength=500, justify="left").pack(anchor="w", padx=28, pady=(0, 18))

            details = [
                ("Mid-semester", f"{mid:.2f} / 30  ({mid_pct:.2f}%)"),
                ("End-semester", f"{end:.2f} / 70  ({end_pct:.2f}%)"),
                ("Total marks", f"{total:.2f} / 100"),
                ("Overall percentage", f"{total:.2f}%"),
                ("Performance change", f"{end_pct-mid_pct:+.2f} percentage points"),
                ("Relative standing", self.student_rank_text(enrollment, total))
            ]
            for label, value in details:
                row = tk.Frame(content, bg="#F3F6FB")
                row.pack(fill="x", padx=24, pady=5)
                tk.Label(row, text=label, bg="#F3F6FB", fg=self.colors["muted"],
                         font=("Segoe UI", 9), anchor="w", wraplength=190,
                         justify="left").pack(side="left", padx=12, pady=11)
                tk.Label(row, text=value, bg="#F3F6FB", fg=self.colors["navy"],
                         font=("Segoe UI", 9, "bold"), anchor="e", wraplength=300,
                         justify="right").pack(side="right", padx=12, pady=11)

        except Error as error:
            messagebox.showerror("Database Error", str(error))

    def student_rank_text(self, enrollment, total):
        con=get_connection(); cur=con.cursor()
        cur.execute("SELECT COUNT(*) FROM StudentData WHERE class_id=(SELECT class_id FROM StudentData WHERE enrollment_no=%s) AND (mid_sem+end_sem)>%s",(enrollment,total))
        ahead=cur.fetchone()[0]; cur.execute("SELECT COUNT(*) FROM StudentData WHERE class_id=(SELECT class_id FROM StudentData WHERE enrollment_no=%s)",(enrollment,)); count=cur.fetchone()[0]
        cur.close(); con.close()
        return f"Rank {ahead+1} of {count} in class"

    def load_student_rows(self, tree, search_text="", sort_by="Enrollment number", order="Ascending", class_id=None):
        for item in tree.get_children():
            tree.delete(item)
        try:
            rows = self.fetch_students(search_text.strip(), class_id)

            # Sort in Python so all displayed sort options work consistently.
            sort_indexes = {
                "Enrollment number": 0,
                "Student name": 1,
                "Mid-sem marks": 2,
                "End-sem marks": 3,
                "Total marks": 4,
                "Percentage": 5
            }

            def sort_key(row):
                enrollment, name, mid, end = row
                mid_value = float(mid)
                end_value = float(end)
                total = mid_value + end_value
                values = (
                    enrollment.casefold(),
                    name.casefold(),
                    mid_value,
                    end_value,
                    total,
                    total  # Total is out of 100, so its numeric value equals percentage.
                )
                return values[sort_indexes[sort_by]]

            rows.sort(key=sort_key, reverse=(order == "Descending"))

            for row in rows:
                self.insert_student_row(tree, row)
        except Error as error:
            messagebox.showerror("Database Error", str(error))

    # -------------------- STATISTICAL ANALYSIS --------------------

    @staticmethod
    def percentile(sorted_values, percentile):
        """Calculate a percentile using linear interpolation."""
        if not sorted_values:
            return 0.0
        if len(sorted_values) == 1:
            return float(sorted_values[0])
        position = (len(sorted_values) - 1) * percentile
        lower = math.floor(position)
        upper = math.ceil(position)
        if lower == upper:
            return float(sorted_values[lower])
        fraction = position - lower
        return (float(sorted_values[lower]) * (1 - fraction)
                + float(sorted_values[upper]) * fraction)

    def show_analysis_for_class(self, class_id):
        self.analysis_class_id = class_id
        self.show_analysis()

    def show_analysis(self):
        self.set_active_nav("Statistical Analysis")
        self.clear_page("Statistical Analysis")

        # Scrollable content keeps the analysis usable on smaller screens.
        wrapper = tk.Frame(self.page, bg=self.colors["background"])
        wrapper.pack(fill="both", expand=True)
        scroll_canvas = tk.Canvas(wrapper, bg=self.colors["background"], highlightthickness=0)
        scrollbar = ttk.Scrollbar(wrapper, orient="vertical", command=scroll_canvas.yview)
        scroll_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        scroll_canvas.pack(side="left", fill="both", expand=True)
        body = tk.Frame(scroll_canvas, bg=self.colors["background"])
        body_window = scroll_canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda _e: scroll_canvas.configure(
            scrollregion=scroll_canvas.bbox("all")))
        scroll_canvas.bind("<Configure>", lambda event: scroll_canvas.itemconfigure(
            body_window, width=event.width))
        wheel_scroll = lambda event: scroll_canvas.yview_scroll(
            int(-1 * (event.delta / 120)), "units")
        scroll_canvas.bind("<MouseWheel>", wheel_scroll)
        body.bind("<MouseWheel>", wheel_scroll)

        tk.Label(
            body, text="Understand the class's overall performance",
            bg=self.colors["background"], fg=self.colors["text"],
            font=("Segoe UI", 15, "bold")
        ).pack(anchor="w")
        tk.Label(
            body,
            text="Descriptive statistics are calculated from the records currently stored in StudentAnalysis.",
            bg=self.colors["background"], fg=self.colors["muted"],
            font=("Segoe UI", 9)
        ).pack(anchor="w", pady=(4, 14))

        class_rows = self.fetch_classes()
        class_labels = {"All classes (overall)": None}
        for cid, cname, bname in class_rows:
            class_labels[f"{bname} / {cname}"] = cid
        filter_bar = tk.Frame(body, bg=self.colors["background"])
        filter_bar.pack(fill="x", pady=(0, 12))
        tk.Label(filter_bar, text="Analyse", bg=self.colors["background"],
                 fg=self.colors["muted"], font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 8))
        selected_id = getattr(self, "analysis_class_id", None)
        selected_label = next((label for label, cid in class_labels.items() if cid == selected_id), "All classes (overall)")
        analysis_class_var = tk.StringVar(value=selected_label)
        analysis_class_box = ttk.Combobox(filter_bar, textvariable=analysis_class_var,
                                          values=list(class_labels), state="readonly", width=34)
        analysis_class_box.pack(side="left")
        analysis_class_box.bind("<<ComboboxSelected>>", lambda _event: self.show_analysis_for_class(class_labels[analysis_class_var.get()]))

        try:
            rows = self.fetch_students(class_id=selected_id)
        except Error as error:
            messagebox.showerror("Database Error", str(error))
            return

        if not rows:
            empty = tk.Frame(body, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
            empty.pack(fill="x", pady=12)
            tk.Label(empty, text="No student records available",
                     bg="white", fg=self.colors["navy"],
                     font=("Segoe UI", 13, "bold")).pack(pady=(24, 6))
            tk.Label(empty, text="Add student records first to generate statistical analysis.",
                     bg="white", fg=self.colors["muted"],
                     font=("Segoe UI", 9)).pack(pady=(0, 24))
            return

        totals = [float(row[2]) + float(row[3]) for row in rows]
        mid_percentages = [float(row[2]) / 30 * 100 for row in rows]
        end_percentages = [float(row[3]) / 70 * 100 for row in rows]
        improvements = [end - mid for mid, end in zip(mid_percentages, end_percentages)]
        sorted_totals = sorted(totals)
        sorted_improvements = sorted(improvements)
        modes = statistics.multimode(totals)
        mode_text = (", ".join(f"{value:.2f}" for value in modes)
                     if len(modes) < len(totals) else "No repeated total")
        mean_total = statistics.mean(totals)
        q1 = self.percentile(sorted_totals, 0.25)
        q3 = self.percentile(sorted_totals, 0.75)
        mean_improvement = statistics.mean(improvements)
        best_index = max(range(len(rows)), key=lambda i: improvements[i])
        lowest_index = min(range(len(rows)), key=lambda i: improvements[i])
        improved_count = sum(value > 0 for value in improvements)
        declined_count = sum(value < 0 for value in improvements)

        # Compact headline cards.
        cards = tk.Frame(body, bg=self.colors["background"])
        cards.pack(fill="x", pady=(0, 16))
        self.summary_card(cards, "STUDENTS", str(len(rows)), "Records analysed", self.colors["blue"])
        self.summary_card(cards, "CLASS MEAN", f"{mean_total:.2f}/100", "Average total marks", self.colors["teal"])
        self.summary_card(cards, "TOP SCORE", f"{max(totals):.2f}/100", "Highest combined marks", self.colors["purple"])
        self.summary_card(cards, "MEAN IMPROVEMENT", f"{mean_improvement:+.2f} pp", "End-sem % minus mid-sem %", self.colors["orange"])

        stats_panel = tk.Frame(body, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
        stats_panel.pack(fill="x", pady=(0, 16))
        tk.Label(stats_panel, text="Statistical Summary", bg="white",
                 fg=self.colors["navy"], font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=18, pady=(15, 8))
        tk.Label(stats_panel,
                 text="Improvement is measured in percentage points (pp): end-sem percentage − mid-sem percentage.",
                 bg="white", fg=self.colors["muted"], font=("Segoe UI", 8)).pack(anchor="w", padx=18, pady=(0, 8))

        stats = [
            ("1. Total students (how many students are included)", str(len(rows))),
            ("2. Mean (average) total marks (the class average)", f"{mean_total:.2f}"),
            ("3. Median total marks (the middle score when sorted)", f"{statistics.median(totals):.2f}"),
            ("4. Mode of total marks (the score that occurs most often)", mode_text),
            ("5. Highest total marks (topper; the best score)", f"{max(totals):.2f} — {rows[totals.index(max(totals))][1]}"),
            ("6. Lowest total marks (the smallest score)", f"{min(totals):.2f}"),
            ("7. Range of total marks (highest score minus lowest score)", f"{max(totals) - min(totals):.2f}"),
            ("8. First quartile (Q1; 25% of scores are at or below this)", f"{q1:.2f}"),
            ("9. Third quartile (Q3; 75% of scores are at or below this)", f"{q3:.2f}"),
            ("10. Interquartile range (IQR; spread of the middle half of scores)", f"{q3 - q1:.2f}"),
            ("11. Population variance (how spread out scores are)", f"{statistics.pvariance(totals):.2f}"),
            ("12. Population standard deviation (typical distance from the average)", f"{statistics.pstdev(totals):.2f}"),
            ("13. Mean absolute deviation (average distance from the average)", f"{statistics.mean(abs(x - mean_total) for x in totals):.2f}"),
            ("14. Average mid-sem percentage (class average in mid-sem)", f"{statistics.mean(mid_percentages):.2f}%"),
            ("15. Average end-sem percentage (class average in end-sem)", f"{statistics.mean(end_percentages):.2f}%"),
            ("16. Mean improvement (average change from mid-sem to end-sem)", f"{mean_improvement:+.2f} pp"),
            ("17. Best improvement (student with the biggest percentage rise)", f"{rows[best_index][1]} ({improvements[best_index]:+.2f} pp)"),
            ("18. Lowest improvement (student with the smallest change)", f"{rows[lowest_index][1]} ({improvements[lowest_index]:+.2f} pp)"),
            ("19. Students who improved (end-sem percentage is higher)", f"{improved_count} of {len(rows)}"),
            ("20. Students whose percentage declined (end-sem percentage is lower)", f"{declined_count} of {len(rows)}"),
        ]
        table_frame = tk.Frame(stats_panel, bg="white")
        table_frame.pack(fill="x", padx=18, pady=(0, 16))
        stats_tree = ttk.Treeview(table_frame, columns=("metric", "value"), show="headings", height=20)
        stats_tree.heading("metric", text="MEASURE")
        stats_tree.heading("value", text="RESULT")
        stats_tree.column("metric", width=570, anchor="w")
        stats_tree.column("value", width=230, anchor="w")
        for metric, value in stats:
            stats_tree.insert("", "end", values=(metric, value))
        stats_tree.pack(fill="x")

        chart_row = tk.Frame(body, bg=self.colors["background"])
        chart_row.pack(fill="x", pady=(0, 18))
        chart1 = tk.Frame(chart_row, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
        chart1.pack(side="left", fill="both", expand=True, padx=(0, 8))
        chart2 = tk.Frame(chart_row, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
        chart2.pack(side="left", fill="both", expand=True, padx=(8, 0))
        tk.Label(chart1, text="Average Exam Performance (%)", bg="white", fg=self.colors["navy"],
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=14, pady=(12, 2))
        tk.Label(chart2, text="Total Marks Distribution", bg="white", fg=self.colors["navy"],
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=14, pady=(12, 2))
        bar_canvas = tk.Canvas(chart1, width=430, height=230, bg="white", highlightthickness=0)
        bar_canvas.pack(fill="both", expand=True, padx=8, pady=6)
        hist_canvas = tk.Canvas(chart2, width=430, height=230, bg="white", highlightthickness=0)
        hist_canvas.pack(fill="both", expand=True, padx=8, pady=6)
        self.draw_analysis_bar_chart(bar_canvas, [
            ("Mid-sem", statistics.mean(mid_percentages)),
            ("End-sem", statistics.mean(end_percentages))
        ])
        buckets = [sum(0 <= score < 40 for score in totals),
                   sum(40 <= score < 50 for score in totals),
                   sum(50 <= score < 60 for score in totals),
                   sum(60 <= score < 70 for score in totals),
                   sum(70 <= score < 80 for score in totals),
                   sum(80 <= score < 90 for score in totals),
                   sum(90 <= score <= 100 for score in totals)]
        self.draw_analysis_histogram(hist_canvas, buckets)

    def draw_analysis_bar_chart(self, canvas, values):
        canvas.delete("all")
        canvas.update_idletasks()
        width = max(canvas.winfo_width(), 400)
        height = max(canvas.winfo_height(), 210)
        left, right, top, bottom = 48, width - 22, 18, height - 42
        canvas.create_line(left, top, left, bottom, fill="#94A3B8")
        canvas.create_line(left, bottom, right, bottom, fill="#94A3B8")
        for tick in (0, 20, 40, 60, 80, 100):
            y = bottom - (bottom - top) * tick / 100
            canvas.create_line(left, y, right, y, fill="#E8EDF5")
            canvas.create_text(left - 8, y, text=str(tick), anchor="e", fill="#64748B", font=("Segoe UI", 8))
        colors = [self.colors["blue"], self.colors["teal"]]
        slot = (right - left) / len(values)
        for index, (label, value) in enumerate(values):
            x1 = left + slot * index + slot * 0.25
            x2 = left + slot * index + slot * 0.75
            y = bottom - (bottom - top) * max(0, min(100, value)) / 100
            canvas.create_rectangle(x1, y, x2, bottom, fill=colors[index], outline="")
            canvas.create_text((x1 + x2) / 2, y - 10, text=f"{value:.1f}%", fill="#1F2937", font=("Segoe UI", 9, "bold"))
            canvas.create_text((x1 + x2) / 2, bottom + 17, text=label, fill="#475569", font=("Segoe UI", 9))

    def draw_analysis_histogram(self, canvas, buckets):
        canvas.delete("all")
        canvas.update_idletasks()
        width = max(canvas.winfo_width(), 400)
        height = max(canvas.winfo_height(), 210)
        left, right, top, bottom = 35, width - 12, 18, height - 48
        canvas.create_line(left, top, left, bottom, fill="#94A3B8")
        canvas.create_line(left, bottom, right, bottom, fill="#94A3B8")
        max_count = max(buckets) or 1
        slot = (right - left) / len(buckets)
        labels = ["0-39", "40-49", "50-59", "60-69", "70-79", "80-89", "90-100"]
        for index, count in enumerate(buckets):
            x1 = left + slot * index + slot * 0.15
            x2 = left + slot * index + slot * 0.85
            y = bottom - (bottom - top) * count / max_count
            canvas.create_rectangle(x1, y, x2, bottom, fill=self.colors["purple"], outline="")
            canvas.create_text((x1 + x2) / 2, y - 9, text=str(count), fill="#1F2937", font=("Segoe UI", 8, "bold"))
            canvas.create_text((x1 + x2) / 2, bottom + 16, text=labels[index], fill="#475569", font=("Segoe UI", 7))
        canvas.create_text((left + right) / 2, height - 9, text="Total marks range", fill="#64748B", font=("Segoe UI", 8))

    # -------------------- ADD / EDIT / DELETE --------------------

    def student_form(self, title, existing=None):
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.geometry("560x680")
        dialog.minsize(500, 580)
        dialog.resizable(True, True)
        dialog.configure(bg="white")
        dialog.transient(self.root)
        dialog.grab_set()

        tk.Label(
            dialog, text=title, bg="white", fg=self.colors["navy"],
            font=("Segoe UI", 17, "bold")
        ).pack(anchor="w", padx=30, pady=(25, 5))
        tk.Label(
            dialog, text="Enter the student's academic details below.",
            bg="white", fg=self.colors["muted"], font=("Segoe UI", 9)
        ).pack(anchor="w", padx=30, pady=(0, 18))

        form = tk.Frame(dialog, bg="white")
        form.pack(fill="x", padx=30)

        class_rows = self.fetch_classes()
        if not class_rows:
            messagebox.showwarning("No classes available", "Please add a branch and class first.", parent=dialog)
            dialog.destroy()
            self.show_structure()
            return
        class_options = {f"{branch} / {class_name}": class_id for class_id, class_name, branch in class_rows}
        existing_class_id = self.fetch_student_class_id(existing[0]) if existing else None
        selected_class_label = next((label for label, cid in class_options.items() if cid == existing_class_id), next(iter(class_options)))

        fields = [
            ("Enrollment Number", existing[0] if existing else ""),
            ("Student Name", existing[1] if existing else ""),
            ("Mid-Sem Marks (out of 30)", str(existing[2]) if existing else ""),
            ("End-Sem Marks (out of 70)", str(existing[3]) if existing else "")
        ]
        entries = []

        for label, value in fields:
            tk.Label(
                form, text=label, bg="white", fg=self.colors["text"],
                font=("Segoe UI", 9, "bold")
            ).pack(anchor="w", pady=(7, 4))
            entry = tk.Entry(
                form, font=("Segoe UI", 10), bd=1, relief="solid",
                highlightthickness=1, highlightcolor=self.colors["blue"]
            )
            entry.pack(fill="x", ipady=7)
            entry.insert(0, value)
            entries.append(entry)

        if existing:
            entries[0].configure(state="disabled")

        tk.Label(form, text="Branch / Class", bg="white", fg=self.colors["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(7, 4))
        class_var = tk.StringVar(value=selected_class_label)
        ttk.Combobox(form, textvariable=class_var, values=list(class_options), state="readonly").pack(fill="x", ipady=5)

        def save():
            enrollment = entries[0].get().strip()
            name = entries[1].get().strip()

            try:
                mid = float(entries[2].get())
                end = float(entries[3].get())
            except ValueError:
                messagebox.showerror("Invalid Input", "Please enter numeric marks.", parent=dialog)
                return

            if not enrollment or not name:
                messagebox.showerror("Missing Details", "Enrollment number and name are required.", parent=dialog)
                return
            if not (0 <= mid <= 30):
                messagebox.showerror("Invalid Marks", "Mid-sem marks must be between 0 and 30.", parent=dialog)
                return
            if not (0 <= end <= 70):
                messagebox.showerror("Invalid Marks", "End-sem marks must be between 0 and 70.", parent=dialog)
                return

            connection = None
            try:
                connection = get_connection()
                cursor = connection.cursor()

                chosen_class_id = class_options[class_var.get()]
                if existing:
                    cursor.execute("""
                        UPDATE StudentData
                        SET name = %s, mid_sem = %s, end_sem = %s, class_id = %s
                        WHERE enrollment_no = %s
                    """, (name, mid, end, chosen_class_id, enrollment))
                    success_message = "Student record updated successfully."
                else:
                    cursor.execute("""
                        INSERT INTO StudentData
                        (enrollment_no, name, mid_sem, end_sem, class_id)
                        VALUES (%s, %s, %s, %s, %s)
                    """, (enrollment, name, mid, end, chosen_class_id))
                    success_message = "Student record added successfully."

                connection.commit()
                cursor.close()
                messagebox.showinfo("Success", success_message, parent=dialog)
                dialog.destroy()
                self.refresh_current_page()

            except mysql.connector.IntegrityError:
                messagebox.showerror(
                    "Duplicate Enrollment",
                    "This enrollment number already exists.",
                    parent=dialog
                )
            except Error as error:
                messagebox.showerror("Database Error", str(error), parent=dialog)
            finally:
                if connection and connection.is_connected():
                    connection.close()

        button_frame = tk.Frame(dialog, bg="white")
        button_frame.pack(fill="x", padx=30, pady=22)
        tk.Button(
            button_frame, text="Cancel", command=dialog.destroy,
            bg="#EDF1F7", fg=self.colors["text"], bd=0, padx=20, pady=9,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        ).pack(side="right", padx=(8, 0))
        tk.Button(
            button_frame, text="Save Student", command=save,
            bg=self.colors["navy"], fg="white", bd=0, padx=20, pady=9,
            font=("Segoe UI", 9, "bold"), cursor="hand2"
        ).pack(side="right")

        entries[1].focus_set()
        dialog.bind("<Return>", lambda _event: save())
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    # -------------------- BULK STUDENT IMPORT --------------------

    def import_students_dialog(self):
        """Preview and safely import student records from CSV or Excel."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Import Students")
        dialog.geometry("1000x720")
        dialog.minsize(800, 580)
        dialog.resizable(True, True)
        dialog.configure(bg="white")
        dialog.transient(self.root)

        tk.Label(
            dialog, text="Import Student Records", bg="white",
            fg=self.colors["navy"], font=("Segoe UI", 18, "bold")
        ).pack(anchor="w", padx=24, pady=(20, 4))
        tk.Label(
            dialog,
            text="Select a CSV or Excel file, review the records, then import valid rows.",
            bg="white", fg=self.colors["muted"], font=("Segoe UI", 9)
        ).pack(anchor="w", padx=24, pady=(0, 14))

        required_headers = [
            "Enrollment Number", "Student Name", "Mid-Sem Marks",
            "End-Sem Marks", "Branch", "Class"
        ]
        help_text = (
            "Required columns: " + " | ".join(required_headers) +
            "   •   Mid-sem: 0–30   •   End-sem: 0–70\n"
            "Branch and Class must already exist under Branches & Classes. "
            "Existing enrollment numbers will be skipped, never overwritten."
        )
        tk.Label(
            dialog, text=help_text, bg="#F3F6FB", fg=self.colors["text"],
            font=("Segoe UI", 9), justify="left", wraplength=880,
            padx=12, pady=10
        ).pack(fill="x", padx=24, pady=(0, 14))

        file_row = tk.Frame(dialog, bg="white")
        file_row.pack(fill="x", padx=24, pady=(0, 10))
        path_var = tk.StringVar()
        path_entry = tk.Entry(file_row, textvariable=path_var, font=("Segoe UI", 9),
                              state="readonly", readonlybackground="#F8FAFC")
        path_entry.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 8))
        status_var = tk.StringVar(value="Choose a file to begin.")

        state = {"valid": [], "invalid": 0, "skipped": 0, "loaded": False}
        preview_frame = tk.Frame(dialog, bg="white")
        preview_frame.pack(fill="both", expand=True, padx=24, pady=(0, 8))
        columns = ("line", "enrollment", "name", "branch_class", "marks", "status")
        preview = ttk.Treeview(preview_frame, columns=columns, show="headings", height=13)
        headings = {
            "line": ("Row", 55), "enrollment": ("Enrollment", 115),
            "name": ("Student Name", 160), "branch_class": ("Branch / Class", 175),
            "marks": ("Mid / End", 100), "status": ("Import Status", 260)
        }
        for col, (heading, width) in headings.items():
            preview.heading(col, text=heading)
            preview.column(col, width=width, anchor="w" if col in ("name", "branch_class", "status") else "center")
        ybar = ttk.Scrollbar(preview_frame, orient="vertical", command=preview.yview)
        xbar = ttk.Scrollbar(preview_frame, orient="horizontal", command=preview.xview)
        preview.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        preview.grid(row=0, column=0, sticky="nsew")
        ybar.grid(row=0, column=1, sticky="ns")
        xbar.grid(row=1, column=0, sticky="ew")
        preview_frame.rowconfigure(0, weight=1)
        preview_frame.columnconfigure(0, weight=1)
        preview.tag_configure("valid", foreground="#16845B")
        preview.tag_configure("error", foreground="#C24141")
        preview.tag_configure("skip", foreground="#A16207")

        tk.Label(dialog, textvariable=status_var, bg="white", fg=self.colors["muted"],
                 font=("Segoe UI", 9), anchor="w").pack(fill="x", padx=24, pady=(2, 10))

        def normalize_header(value):
            return "".join(ch.lower() for ch in str(value or "") if ch.isalnum())

        aliases = {
            "enrollment": {"enrollmentnumber", "enrollmentno", "enrollment", "rollno", "studentid"},
            "name": {"studentname", "name"},
            "mid": {"midsemmarks", "midsem", "midsemester", "midsemmark"},
            "end": {"endsemmarks", "endsem", "endsemester", "endsemmark"},
            "branch": {"branch", "branchname"},
            "class": {"class", "classname", "section"}
        }

        def read_file(filename):
            suffix = filename.lower().rsplit(".", 1)[-1]
            if suffix == "csv":
                with open(filename, "r", newline="", encoding="utf-8-sig") as handle:
                    return list(csv.reader(handle))
            if suffix in ("xlsx", "xlsm"):
                try:
                    from openpyxl import load_workbook
                except ImportError:
                    raise ValueError("Excel import requires openpyxl. Install it using: pip install openpyxl")
                workbook = load_workbook(filename, read_only=True, data_only=True)
                sheet = workbook.active
                rows = [list(row) for row in sheet.iter_rows(values_only=True)]
                workbook.close()
                return rows
            raise ValueError("Please choose a .csv, .xlsx, or .xlsm file.")

        def browse_file():
            filename = filedialog.askopenfilename(
                parent=dialog, title="Choose student data file",
                filetypes=[("Supported files", "*.csv *.xlsx *.xlsm"),
                           ("CSV files", "*.csv"), ("Excel files", "*.xlsx *.xlsm")]
            )
            if not filename:
                return
            path_var.set(filename)
            try:
                raw_rows = read_file(filename)
                if not raw_rows:
                    raise ValueError("The selected file is empty.")
                header_row = [normalize_header(v) for v in raw_rows[0]]
                positions = {}
                for field, names in aliases.items():
                    found = next((i for i, heading in enumerate(header_row) if heading in names), None)
                    if found is not None:
                        positions[field] = found
                missing = [field for field in aliases if field not in positions]
                if missing:
                    display = {"enrollment":"Enrollment Number", "name":"Student Name",
                               "mid":"Mid-Sem Marks", "end":"End-Sem Marks",
                               "branch":"Branch", "class":"Class"}
                    raise ValueError("Missing required column(s): " + ", ".join(display[x] for x in missing))

                con = get_connection()
                cur = con.cursor()
                cur.execute("SELECT c.class_id, c.class_name, b.branch_name FROM Classes c JOIN Branches b ON c.branch_id=b.branch_id")
                class_lookup = {(str(branch).strip().casefold(), str(class_name).strip().casefold()): class_id
                                for class_id, class_name, branch in cur.fetchall()}
                cur.execute("SELECT enrollment_no FROM StudentData")
                existing_enrollments = {str(row[0]).strip().casefold() for row in cur.fetchall()}
                cur.close()
                con.close()

                for item in preview.get_children():
                    preview.delete(item)
                valid_records = []
                invalid_count = 0
                skipped_count = 0
                seen_in_file = set()
                for row_number, values in enumerate(raw_rows[1:], start=2):
                    if not values or not any(str(v).strip() for v in values if v is not None):
                        continue
                    def cell(field):
                        idx = positions[field]
                        return values[idx] if idx < len(values) and values[idx] is not None else ""
                    enrollment = str(cell("enrollment")).strip()
                    name = str(cell("name")).strip()
                    branch = str(cell("branch")).strip()
                    class_name = str(cell("class")).strip()
                    try:
                        mid = float(str(cell("mid")).strip())
                        end = float(str(cell("end")).strip())
                        if not math.isfinite(mid) or not math.isfinite(end):
                            raise ValueError
                    except (TypeError, ValueError):
                        mid = end = None
                    issues = []
                    if not enrollment: issues.append("Enrollment number is missing")
                    if not name: issues.append("Student name is missing")
                    if mid is None: issues.append("Mid-sem marks must be numeric")
                    elif not 0 <= mid <= 30: issues.append("Mid-sem marks must be between 0 and 30")
                    if end is None: issues.append("End-sem marks must be numeric")
                    elif not 0 <= end <= 70: issues.append("End-sem marks must be between 0 and 70")
                    class_id = class_lookup.get((branch.casefold(), class_name.casefold()))
                    if not branch or not class_name:
                        issues.append("Branch and class are required")
                    elif class_id is None:
                        issues.append("Branch / class does not exist")
                    enrollment_key = enrollment.casefold()
                    if enrollment and (enrollment_key in existing_enrollments or enrollment_key in seen_in_file):
                        status = "Skipped: duplicate enrollment"
                        tag = "skip"
                        skipped_count += 1
                    elif issues:
                        status = "Error: " + "; ".join(issues)
                        tag = "error"
                        invalid_count += 1
                    else:
                        status = "Ready to import"
                        tag = "valid"
                        valid_records.append((enrollment, name, mid, end, class_id))
                    if enrollment:
                        seen_in_file.add(enrollment_key)
                    mark_text = f"{mid:g} / {end:g}" if mid is not None and end is not None else "Invalid marks"
                    preview.insert("", "end", values=(row_number, enrollment or "—", name or "—",
                                                         f"{branch} / {class_name}", mark_text, status), tags=(tag,))

                state.update(valid=valid_records, invalid=invalid_count,
                             skipped=skipped_count, loaded=True)
                status_var.set(f"{len(valid_records)} ready to import   •   {invalid_count} with errors   •   {skipped_count} duplicate(s) skipped")
                import_button.configure(state="normal" if valid_records else "disabled")
            except (ValueError, OSError, csv.Error, Error) as error:
                state.update(valid=[], invalid=0, skipped=0, loaded=False)
                import_button.configure(state="disabled")
                messagebox.showerror("Could Not Read File", str(error), parent=dialog)
                status_var.set("Could not load this file. Check its format and headings.")

        def download_template():
            filename = filedialog.asksaveasfilename(
                parent=dialog, title="Save student import template",
                defaultextension=".csv", initialfile="student_import_template.csv",
                filetypes=[("CSV files", "*.csv")]
            )
            if not filename:
                return
            try:
                with open(filename, "w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.writer(handle)
                    writer.writerow(required_headers)
                    writer.writerow(["IT001", "Example Student", 22, 55, "Information Technology", "Class A"])
                messagebox.showinfo("Template Saved", "Template saved. Replace the example row with your student data and use branch/class names that already exist in the application.", parent=dialog)
            except OSError as error:
                messagebox.showerror("Could Not Save Template", str(error), parent=dialog)

        def import_records():
            records = state["valid"]
            if not records:
                return
            if not messagebox.askyesno(
                "Confirm Import",
                f"Import {len(records)} valid student record(s)?\n\n"
                "Existing records will not be changed. Rows with errors or duplicate enrollment numbers will be skipped.",
                parent=dialog
            ):
                return
            con = None
            try:
                con = get_connection()
                cur = con.cursor()
                cur.executemany("""
                    INSERT IGNORE INTO StudentData
                    (enrollment_no, name, mid_sem, end_sem, class_id)
                    VALUES (%s, %s, %s, %s, %s)
                """, records)
                imported = cur.rowcount
                con.commit()
                cur.close()
                con.close()
                con = None
                messagebox.showinfo(
                    "Import Complete",
                    f"Successfully imported {imported} student record(s).\n"
                    f"{len(records) - imported} record(s) were skipped because their enrollment number already exists.",
                    parent=dialog
                )
                dialog.destroy()
                self.refresh_current_page()
            except Error as error:
                if con:
                    con.rollback()
                messagebox.showerror("Import Failed", str(error), parent=dialog)
            finally:
                if con and con.is_connected():
                    con.close()

        tk.Button(file_row, text="Browse…", command=browse_file,
                  bg="#E2EAF7", fg=self.colors["navy"], bd=0, padx=16, pady=9,
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side="left")

        button_row = tk.Frame(dialog, bg="white")
        button_row.pack(fill="x", padx=24, pady=(0, 20))
        tk.Button(button_row, text="Download CSV Template", command=download_template,
                  bg="#F1F5F9", fg=self.colors["text"], bd=0, padx=14, pady=9,
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side="left")
        tk.Button(button_row, text="Close", command=dialog.destroy,
                  bg="#F1F5F9", fg=self.colors["text"], bd=0, padx=16, pady=9,
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side="right", padx=(8, 0))
        import_button = tk.Button(button_row, text="Import Valid Records", command=import_records,
                                  state="disabled", bg=self.colors["navy"], fg="white", bd=0,
                                  padx=16, pady=9, font=("Segoe UI", 9, "bold"), cursor="hand2")
        import_button.pack(side="right")

    def add_student_dialog(self):
        self.student_form("Add New Student")

    def edit_selected(self, tree):
        selected = tree.selection()
        if not selected:
            messagebox.showwarning("Select Student", "Please select a student to edit.")
            return

        values = tree.item(selected[0], "values")
        enrollment = values[0]

        try:
            rows = self.fetch_students(enrollment)
            student = next((row for row in rows if row[0] == enrollment), None)
            if student:
                self.student_form("Edit Student Record", student)
        except Error as error:
            messagebox.showerror("Database Error", str(error))

    def delete_selected(self, tree):
        selected = tree.selection()
        if not selected:
            messagebox.showwarning("Select Students", "Please select one or more students to delete.")
            return

        records = []
        for item in selected:
            values = tree.item(item, "values")
            if values:
                records.append((str(values[0]), str(values[1])))
        if not records:
            return
        preview = "\n".join(f"• {name} ({enrollment})" for enrollment, name in records[:12])
        if len(records) > 12:
            preview += f"\n• ...and {len(records) - 12} more"
        if not messagebox.askyesno(
            "Confirm Bulk Deletion",
            f"Permanently delete {len(records)} selected student record(s)?\n\n{preview}\n\n"
            "This removes matching records from both numeric-mark and GTU-grade data, where present."
        ):
            return

        connection = None
        try:
            connection = get_connection()
            cursor = connection.cursor()
            placeholders = ",".join(["%s"] * len(records))
            enrollments = [record[0] for record in records]
            cursor.execute(f"DELETE FROM StudentData WHERE enrollment_no IN ({placeholders})", enrollments)
            numeric_deleted = cursor.rowcount
            cursor.execute(f"DELETE FROM GradeData WHERE enrollment_no IN ({placeholders})", enrollments)
            grades_deleted = cursor.rowcount
            connection.commit()
            cursor.close()
            connection.close()
            connection = None
            messagebox.showinfo(
                "Deletion Complete",
                f"Deleted {len(records)} selected student(s).\n"
                f"Numeric records removed: {numeric_deleted}\nGTU grade records removed: {grades_deleted}"
            )
            self.refresh_current_page()
        except Error as error:
            if connection:
                connection.rollback()
            messagebox.showerror("Database Error", str(error))
        finally:
            if connection and connection.is_connected():
                connection.close()

    # -------------------- GTU LETTER-GRADE ANALYSIS --------------------

    GTU_GRADE_POINTS = {"AA": 10, "AB": 9, "BB": 8, "BC": 7,
                        "CC": 6, "CD": 5, "DD": 4, "FF": 0}

    def import_grade_csv_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Import GTU Letter Grades")
        dialog.geometry("980x700")
        dialog.minsize(760, 540)
        dialog.resizable(True, True)
        dialog.configure(bg="white")
        dialog.transient(self.root)
        tk.Label(dialog, text="Import GTU Grade CSV", bg="white", fg=self.colors["navy"],
                 font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=24, pady=(20, 5))
        tk.Label(dialog,
                 text="Expected columns: Enrollment Number, Student Name, Mid-Sem Marks, End-Sem Marks, Branch, Class. "
                      "The two exam columns should contain GTU letter grades.",
                 bg="white", fg=self.colors["muted"], font=("Segoe UI", 9), wraplength=900,
                 justify="left").pack(anchor="w", padx=24, pady=(0, 12))
        path_var = tk.StringVar(value="No file selected")
        tk.Label(dialog, textvariable=path_var, bg="#F3F6FB", fg=self.colors["text"],
                 anchor="w", padx=10, pady=9).pack(fill="x", padx=24, pady=(0, 10))
        cols=("row", "enrollment", "name", "mid", "end", "class", "status")
        frame=tk.Frame(dialog, bg="white"); frame.pack(fill="both", expand=True, padx=24, pady=8)
        tree=ttk.Treeview(frame, columns=cols, show="headings", height=14)
        widths={"row":50,"enrollment":150,"name":210,"mid":70,"end":70,"class":180,"status":180}
        for col in cols:
            tree.heading(col,text={"row":"Row","enrollment":"Enrollment","name":"Student Name","mid":"Mid Grade","end":"End Grade","class":"Branch / Class","status":"Status"}[col])
            tree.column(col,width=widths[col],anchor="w" if col in ("name","class","status") else "center")
        ybar=ttk.Scrollbar(frame,orient="vertical",command=tree.yview); tree.configure(yscrollcommand=ybar.set)
        tree.pack(side="left",fill="both",expand=True); ybar.pack(side="right",fill="y")
        status_var=tk.StringVar(value="Choose your CSV file.")
        tk.Label(dialog,textvariable=status_var,bg="white",fg=self.colors["muted"],anchor="w").pack(fill="x",padx=24,pady=5)
        state={"records":[]}

        def browse():
            filename=filedialog.askopenfilename(parent=dialog,title="Choose GTU grade CSV",filetypes=[("CSV files","*.csv")])
            if not filename: return
            try:
                with open(filename,"r",encoding="utf-8-sig",newline="") as f:
                    reader=csv.DictReader(f)
                    required=["Enrollment Number","Student Name","Mid-Sem Marks","End-Sem Marks","Branch","Class"]
                    if not reader.fieldnames: raise ValueError("The CSV has no header row.")
                    norm=lambda x:" ".join(str(x or "").strip().casefold().replace("_"," ").split())
                    headers={norm(h):h for h in reader.fieldnames}
                    missing=[h for h in required if norm(h) not in headers]
                    if missing: raise ValueError("Missing columns: "+", ".join(missing))
                    raw=list(reader)
                con=get_connection(); cur=con.cursor()
                cur.execute("SELECT c.class_id,c.class_name,b.branch_name FROM Classes c JOIN Branches b ON b.branch_id=c.branch_id")
                class_lookup={(b.strip().casefold(),c.strip().casefold()):cid for cid,c,b in cur.fetchall()}
                cur.execute("SELECT enrollment_no FROM GradeData")
                existing={str(r[0]).casefold() for r in cur.fetchall()}
                cur.close(); con.close()
                for item in tree.get_children(): tree.delete(item)
                valid=[]; seen=set(); invalid=0; skipped=0
                for line,row in enumerate(raw,start=2):
                    get=lambda h:str(row.get(headers[norm(h)],"") or "").strip()
                    enrollment,name=get(required[0]),get(required[1])
                    mid,end=get(required[2]).upper(),get(required[3]).upper()
                    branch,cl=get(required[4]),get(required[5])
                    issues=[]
                    if not enrollment: issues.append("Missing enrollment")
                    if not name: issues.append("Missing name")
                    if mid not in self.GTU_GRADE_POINTS: issues.append("Invalid mid grade")
                    if end not in self.GTU_GRADE_POINTS: issues.append("Invalid end grade")
                    cid=class_lookup.get((branch.casefold(),cl.casefold()))
                    if cid is None: issues.append("Branch/class not found")
                    key=enrollment.casefold()
                    if key and (key in existing or key in seen):
                        result="Skipped: duplicate"; skipped+=1
                    elif issues:
                        result="Error: "+", ".join(issues); invalid+=1
                    else:
                        result="Ready"; valid.append((enrollment,name,mid,end,cid))
                    if key: seen.add(key)
                    tree.insert("","end",values=(line,enrollment or "—",name or "—",mid or "—",end or "—",f"{branch} / {cl}",result))
                state["records"]=valid
                status_var.set(f"{len(valid)} ready • {invalid} invalid • {skipped} duplicate(s) skipped")
                import_btn.configure(state="normal" if valid else "disabled")
                path_var.set(filename)
            except (OSError,csv.Error,ValueError,Error) as exc:
                state["records"]=[]; import_btn.configure(state="disabled")
                messagebox.showerror("Could Not Load CSV",str(exc),parent=dialog)

        def do_import():
            records=state["records"]
            if not records: return
            if not messagebox.askyesno("Confirm Grade Import",f"Import {len(records)} GTU grade record(s)? Existing grade records will be skipped.",parent=dialog): return
            con=None
            try:
                con=get_connection(); cur=con.cursor()
                cur.executemany("INSERT IGNORE INTO GradeData (enrollment_no,name,mid_grade,end_grade,class_id) VALUES (%s,%s,%s,%s,%s)",records)
                count=cur.rowcount; con.commit(); cur.close(); con.close(); con=None
                messagebox.showinfo("Import Complete",f"Imported {count} GTU grade record(s).",parent=dialog)
                dialog.destroy(); self.show_grade_analysis()
            except Error as exc:
                if con: con.rollback()
                messagebox.showerror("Import Failed",str(exc),parent=dialog)
            finally:
                if con and con.is_connected(): con.close()

        btnrow=tk.Frame(dialog,bg="white"); btnrow.pack(fill="x",padx=24,pady=(4,18))
        tk.Button(btnrow,text="Browse CSV",command=browse,bg="#E2EAF7",fg=self.colors["navy"],bd=0,padx=16,pady=9).pack(side="left")
        tk.Button(btnrow,text="Close",command=dialog.destroy,bg="#F1F5F9",fg=self.colors["text"],bd=0,padx=16,pady=9).pack(side="right",padx=6)
        import_btn=tk.Button(btnrow,text="Import Valid Grades",command=do_import,state="disabled",bg=self.colors["navy"],fg="white",bd=0,padx=16,pady=9)
        import_btn.pack(side="right")

    def show_grade_analysis(self):
        """Detailed GTU grade analysis parallel to the marks-based analysis page."""
        self.set_active_nav("Student Records")
        self.clear_page("GTU Grade Analysis")
        tk.Label(self.page, text="GTU Letter-Grade Analysis", bg=self.colors["background"],
                 fg=self.colors["navy"], font=("Segoe UI", 17, "bold")).pack(anchor="w", pady=(0, 4))
        tk.Label(self.page,
                 text="Full statistical analysis of letter grades. Grade points are used as an ordered scale (AA=10, AB=9, BB=8, BC=7, CC=6, CD=5, DD=4, FF=0); they are not percentages or official SPI.",
                 bg=self.colors["background"], fg=self.colors["muted"], font=("Segoe UI", 9),
                 wraplength=1100, justify="left").pack(anchor="w", pady=(0, 8))

        # Keep student administration easy to find instead of hiding it beneath the charts.
        management_nav = tk.Frame(self.page, bg=self.colors["background"])
        management_nav.pack(fill="x", pady=(0, 12))
        tk.Button(management_nav, text="Open GTU Student Management  →",
                  command=self.show_grade_management, bg=self.colors["navy"], fg="white",
                  bd=0, padx=18, pady=10, font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side="left")
        tk.Label(management_nav, text="Search, add, update and bulk-delete grade students on the next screen.",
                 bg=self.colors["background"], fg=self.colors["muted"],
                 font=("Segoe UI", 9)).pack(side="left", padx=12)

        class_rows = self.fetch_classes()
        labels = {"All classes (overall)": None}
        for cid, cname, bname in class_rows:
            labels[f"{bname} / {cname}"] = cid
        bar = tk.Frame(self.page, bg=self.colors["background"])
        bar.pack(fill="x", pady=(0, 12))
        tk.Label(bar, text="Analyse", bg=self.colors["background"], fg=self.colors["muted"],
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 8))
        selected_id = getattr(self, "grade_analysis_class_id", None)
        selected_label = next((label for label, cid in labels.items() if cid == selected_id), "All classes (overall)")
        var = tk.StringVar(value=selected_label)
        box = ttk.Combobox(bar, textvariable=var, values=list(labels), state="readonly", width=36)
        box.pack(side="left")

        cards = tk.Frame(self.page, bg=self.colors["background"])
        cards.pack(fill="x", pady=(0, 12))
        stats_panel = tk.Frame(self.page, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
        stats_panel.pack(fill="x", pady=(0, 12))
        tk.Label(stats_panel, text="Detailed Statistical Measures", bg="white", fg=self.colors["navy"],
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=18, pady=(14, 4))
        tk.Label(stats_panel,
                 text="Spread and averages are calculated from grade points. Grade improvement means the change in grade points from Mid-Sem to End-Sem.",
                 bg="white", fg=self.colors["muted"], font=("Segoe UI", 8), wraplength=1000,
                 justify="left").pack(anchor="w", padx=18, pady=(0, 8))
        stats_tree = ttk.Treeview(stats_panel, columns=("metric", "value"), show="headings", height=20)
        stats_tree.heading("metric", text="MEASURE")
        stats_tree.heading("value", text="RESULT")
        stats_tree.column("metric", width=650, anchor="w")
        stats_tree.column("value", width=280, anchor="w")
        stats_tree.pack(fill="x", padx=18, pady=(0, 15))

        distribution_panel = tk.Frame(self.page, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
        distribution_panel.pack(fill="x", pady=(0, 12))
        tk.Label(distribution_panel, text="Grade Distribution", bg="white", fg=self.colors["navy"],
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=18, pady=(14, 5))
        distribution_tree = ttk.Treeview(distribution_panel, columns=("grade", "points", "mid", "end"),
                                         show="headings", height=8)
        for col, heading, width in [("grade", "GRADE", 130), ("points", "GRADE POINT", 150),
                                    ("mid", "MID-SEM COUNT", 180), ("end", "END-SEM COUNT", 180)]:
            distribution_tree.heading(col, text=heading)
            distribution_tree.column(col, width=width, anchor="center")
        distribution_tree.pack(fill="x", padx=18, pady=(0, 15))

        chart_row = tk.Frame(self.page, bg=self.colors["background"])
        chart_row.pack(fill="x", pady=(0, 12))
        avg_chart_panel = tk.Frame(chart_row, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
        avg_chart_panel.pack(side="left", fill="both", expand=True, padx=(0, 6))
        dist_chart_panel = tk.Frame(chart_row, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
        dist_chart_panel.pack(side="left", fill="both", expand=True, padx=(6, 0))
        tk.Label(avg_chart_panel, text="Average Grade Points", bg="white", fg=self.colors["navy"],
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=14, pady=(10, 2))
        tk.Label(dist_chart_panel, text="Grade Frequency (both exams)", bg="white", fg=self.colors["navy"],
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=14, pady=(10, 2))
        avg_canvas = tk.Canvas(avg_chart_panel, height=220, bg="white", highlightthickness=0)
        avg_canvas.pack(fill="both", expand=True, padx=8, pady=5)
        dist_canvas = tk.Canvas(dist_chart_panel, height=220, bg="white", highlightthickness=0)
        dist_canvas.pack(fill="both", expand=True, padx=8, pady=5)

        records_panel = tk.Frame(self.page, bg="white", highlightbackground=self.colors["border"], highlightthickness=1)
        records_panel.pack(fill="both", expand=True)
        records_top = tk.Frame(records_panel, bg="white")
        records_top.pack(fill="x", padx=14, pady=(12, 7))
        tk.Label(records_top, text="Student Grade Records", bg="white",
                 fg=self.colors["navy"], font=("Segoe UI", 11, "bold")).pack(side="left")
        tk.Label(records_top, text="  (Ctrl/Shift to select multiple)", bg="white",
                 fg=self.colors["muted"], font=("Segoe UI", 8)).pack(side="left")
        search_row = tk.Frame(records_panel, bg="white")
        search_row.pack(fill="x", padx=14, pady=(0, 9))
        grade_search_var = tk.StringVar()
        grade_search = tk.Entry(search_row, textvariable=grade_search_var, font=("Segoe UI", 9),
                                bd=0, relief="flat", bg="#F3F6FB", fg=self.colors["text"])
        grade_search.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        actions = tk.Frame(search_row, bg="white")
        actions.pack(side="right")
        grade_tree = ttk.Treeview(records_panel, columns=("enroll", "name", "mid", "end", "change"),
                                  show="headings", selectmode="extended", height=14)
        for col, heading, width in [("enroll", "Enrollment Number", 180), ("name", "Student Name", 280),
                                     ("mid", "Mid-Sem Grade", 130), ("end", "End-Sem Grade", 130),
                                     ("change", "Grade-Point Change", 160)]:
            grade_tree.heading(col, text=heading)
            grade_tree.column(col, width=width, anchor="center")
        grade_tree.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        tk.Button(actions, text="Search", command=lambda: render_grade_records(),
                  bg="#E2EAF7", fg=self.colors["navy"], bd=0, padx=10, pady=7).pack(side="left", padx=3)
        tk.Button(actions, text="Add Grade Student", command=lambda: self.grade_student_form(),
                  bg=self.colors["navy"], fg="white", bd=0, padx=10, pady=7).pack(side="left", padx=3)
        tk.Button(actions, text="Update Selected", command=lambda: self.edit_selected_grade(grade_tree),
                  bg="#E2EAF7", fg=self.colors["navy"], bd=0, padx=10, pady=7).pack(side="left", padx=3)
        tk.Button(actions, text="View Stats", command=lambda: self.show_individual_grade_stats(grade_tree),
                  bg="#E7F5EF", fg=self.colors["green"], bd=0, padx=10, pady=7).pack(side="left", padx=3)
        tk.Button(actions, text="Delete Selected", command=lambda: self.delete_selected(grade_tree),
                  bg="#FCE8E8", fg=self.colors["danger"], bd=0, padx=10, pady=7).pack(side="left", padx=3)

        current_grade_data = []
        def render_grade_records():
            for item in grade_tree.get_children():
                grade_tree.delete(item)
            needle = grade_search_var.get().strip().casefold()
            for record in current_grade_data:
                enrollment, name, mid_grade, end_grade = record
                if needle and needle not in enrollment.casefold() and needle not in name.casefold():
                    continue
                change = self.GTU_GRADE_POINTS[end_grade] - self.GTU_GRADE_POINTS[mid_grade]
                grade_tree.insert("", "end", values=(enrollment, name, mid_grade, end_grade,
                                                        f"{change:+d}"))

        grade_search.bind("<KeyRelease>", lambda _event: render_grade_records())

        def load(*_):
            for widget in cards.winfo_children():
                widget.destroy()
            for item in stats_tree.get_children():
                stats_tree.delete(item)
            for item in distribution_tree.get_children():
                distribution_tree.delete(item)
            for item in grade_tree.get_children():
                grade_tree.delete(item)
            cid = labels[var.get()]
            self.grade_analysis_class_id = cid
            connection = None
            try:
                connection = get_connection()
                cursor = connection.cursor()
                query = "SELECT g.enrollment_no,g.name,g.mid_grade,g.end_grade FROM GradeData g"
                args = ()
                if cid is not None:
                    query += " WHERE g.class_id=%s"
                    args = (cid,)
                query += " ORDER BY g.enrollment_no"
                cursor.execute(query, args)
                data = cursor.fetchall()
                cursor.close()
                connection.close()
                connection = None
            except Error as error:
                if connection:
                    connection.close()
                messagebox.showerror("Database Error", str(error))
                return

            current_grade_data.clear()
            current_grade_data.extend(data)
            render_grade_records()

            if not data:
                tk.Label(cards, text="No grade records available for this selection. Import a GTU grade CSV first.",
                         bg="white", fg=self.colors["muted"], font=("Segoe UI", 10), pady=18).pack(fill="x")
                return

            points = self.GTU_GRADE_POINTS
            mid_grades = [r[2] for r in data]
            end_grades = [r[3] for r in data]
            mid_pts = [points[g] for g in mid_grades]
            end_pts = [points[g] for g in end_grades]
            combined = [(a + b) / 2 for a, b in zip(mid_pts, end_pts)]
            changes = [b - a for a, b in zip(mid_pts, end_pts)]
            mean_combined = statistics.mean(combined)
            sorted_combined = sorted(combined)
            q1 = self.percentile(sorted_combined, .25)
            q3 = self.percentile(sorted_combined, .75)
            modes = statistics.multimode(combined)
            mode_text = (", ".join(f"{v:.2f}" for v in modes) if len(modes) < len(combined) else "No repeated value")
            improved = sum(x > 0 for x in changes)
            declined = sum(x < 0 for x in changes)
            unchanged = sum(x == 0 for x in changes)
            best_i = max(range(len(data)), key=lambda i: changes[i])
            worst_i = min(range(len(data)), key=lambda i: changes[i])
            topper_i = max(range(len(data)), key=lambda i: combined[i])
            lowest_i = min(range(len(data)), key=lambda i: combined[i])
            mid_mode = statistics.multimode(mid_grades)
            end_mode = statistics.multimode(end_grades)
            mid_mode_text = ", ".join(mid_mode) if len(mid_mode) < len(mid_grades) else "No repeated grade"
            end_mode_text = ", ".join(end_mode) if len(end_mode) < len(end_grades) else "No repeated grade"

            self.summary_card(cards, "STUDENTS", str(len(data)), "Grade records analysed", self.colors["blue"])
            self.summary_card(cards, "MID-SEM AVG", f"{statistics.mean(mid_pts):.2f}/10", "Average grade points", self.colors["teal"])
            self.summary_card(cards, "END-SEM AVG", f"{statistics.mean(end_pts):.2f}/10", "Average grade points", self.colors["purple"])
            self.summary_card(cards, "IMPROVED", str(improved), "Higher end-sem grade points", self.colors["orange"])

            stats = [
                ("1. Total students (number of grade records included)", str(len(data))),
                ("2. Mean combined grade points (average of mid-sem and end-sem points)", f"{mean_combined:.2f}/10"),
                ("3. Median combined grade points (middle value when sorted)", f"{statistics.median(combined):.2f}/10"),
                ("4. Mode of combined grade points (most frequently occurring value)", mode_text),
                ("5. Highest combined grade points (top-performing student)", f"{data[topper_i][1]} ({combined[topper_i]:.2f}/10; {mid_grades[topper_i]} / {end_grades[topper_i]})"),
                ("6. Lowest combined grade points (lowest combined result)", f"{data[lowest_i][1]} ({combined[lowest_i]:.2f}/10; {mid_grades[lowest_i]} / {end_grades[lowest_i]})"),
                ("7. Range (highest minus lowest combined grade points)", f"{max(combined)-min(combined):.2f}"),
                ("8. First quartile Q1 (25% of combined values are at or below this)", f"{q1:.2f}"),
                ("9. Third quartile Q3 (75% of combined values are at or below this)", f"{q3:.2f}"),
                ("10. Interquartile range (spread of the middle half of results)", f"{q3-q1:.2f}"),
                ("11. Population variance (how spread out combined grade points are)", f"{statistics.pvariance(combined):.2f}"),
                ("12. Population standard deviation (typical distance from the average)", f"{statistics.pstdev(combined):.2f}"),
                ("13. Mean absolute deviation (average distance from the average)", f"{statistics.mean(abs(x-mean_combined) for x in combined):.2f}"),
                ("14. Average mid-sem grade points (class average in mid-sem)", f"{statistics.mean(mid_pts):.2f}/10"),
                ("15. Average end-sem grade points (class average in end-sem)", f"{statistics.mean(end_pts):.2f}/10"),
                ("16. Mean grade improvement (average end-sem minus mid-sem points)", f"{statistics.mean(changes):+.2f} points"),
                ("17. Best improvement (largest rise in grade points)", f"{data[best_i][1]} ({changes[best_i]:+.0f}; {mid_grades[best_i]} to {end_grades[best_i]})"),
                ("18. Lowest improvement (largest fall or smallest rise)", f"{data[worst_i][1]} ({changes[worst_i]:+.0f}; {mid_grades[worst_i]} to {end_grades[worst_i]})"),
                ("19. Students who improved (end-sem grade points are higher)", f"{improved} of {len(data)}"),
                ("20. Students whose grade points declined (end-sem points are lower)", f"{declined} of {len(data)}"),
                ("21. Students with unchanged grade points (same grade-point level)", f"{unchanged} of {len(data)}"),
                ("22. Most common mid-sem grade (grade appearing most often)", mid_mode_text),
                ("23. Most common end-sem grade (grade appearing most often)", end_mode_text),
            ]
            for metric, value in stats:
                stats_tree.insert("", "end", values=(metric, value))

            for grade, gp in points.items():
                mc = mid_grades.count(grade)
                ec = end_grades.count(grade)
                distribution_tree.insert("", "end", values=(grade, gp, mc, ec))
            for row, change in zip(data, changes):
                grade_tree.insert("", "end", values=(row[0], row[1], row[2], row[3], f"{change:+.0f}"))

            # Side-by-side charts mirror the marks-based analysis visualisations.
            avg_canvas.delete("all")
            avg_canvas.update_idletasks()
            cw = max(avg_canvas.winfo_width(), 360)
            ch = max(avg_canvas.winfo_height(), 200)
            left, right, top, bottom = 42, cw - 18, 12, ch - 35
            avg_canvas.create_line(left, top, left, bottom, fill="#94A3B8")
            avg_canvas.create_line(left, bottom, right, bottom, fill="#94A3B8")
            for tick in (0, 2, 4, 6, 8, 10):
                y = bottom - (bottom-top) * tick / 10
                avg_canvas.create_line(left, y, right, y, fill="#E8EDF5")
                avg_canvas.create_text(left-7, y, text=str(tick), anchor="e", fill="#64748B", font=("Segoe UI", 8))
            slot = (right-left) / 2
            for i, (label, value, color) in enumerate([
                ("Mid-sem", statistics.mean(mid_pts), self.colors["blue"]),
                ("End-sem", statistics.mean(end_pts), self.colors["teal"])]):
                x1 = left + slot*i + slot*.25
                x2 = left + slot*i + slot*.75
                y = bottom - (bottom-top) * value / 10
                avg_canvas.create_rectangle(x1, y, x2, bottom, fill=color, outline="")
                avg_canvas.create_text((x1+x2)/2, y-9, text=f"{value:.2f}", fill="#1F2937", font=("Segoe UI", 8, "bold"))
                avg_canvas.create_text((x1+x2)/2, bottom+15, text=label, fill="#475569", font=("Segoe UI", 8))

            dist_canvas.delete("all")
            dist_canvas.update_idletasks()
            dw = max(dist_canvas.winfo_width(), 360)
            dh = max(dist_canvas.winfo_height(), 200)
            dl, dr, dt, db = 28, dw-12, 12, dh-35
            counts = [mid_grades.count(g) + end_grades.count(g) for g in points]
            max_count = max(counts) or 1
            dist_canvas.create_line(dl, db, dr, db, fill="#94A3B8")
            slot = (dr-dl) / len(points)
            for i, (grade, count) in enumerate(zip(points, counts)):
                x1 = dl + slot*i + slot*.18
                x2 = dl + slot*i + slot*.82
                y = db - (db-dt) * count / max_count
                dist_canvas.create_rectangle(x1, y, x2, db, fill=self.colors["purple"], outline="")
                dist_canvas.create_text((x1+x2)/2, y-8, text=str(count), fill="#1F2937", font=("Segoe UI", 7, "bold"))
                dist_canvas.create_text((x1+x2)/2, db+14, text=grade, fill="#475569", font=("Segoe UI", 8))

        box.bind("<<ComboboxSelected>>", load)
        load()

    def show_grade_management(self):
        """Dedicated, immediately visible management screen for GTU grade records."""
        self.set_active_nav("Student Records")
        self.clear_page("GTU Student Management")

        heading = tk.Frame(self.page, bg=self.colors["background"])
        heading.pack(fill="x", pady=(0, 12))
        tk.Label(heading, text="GTU Grade Student Management", bg=self.colors["background"],
                 fg=self.colors["navy"], font=("Segoe UI", 17, "bold")).pack(anchor="w")
        tk.Label(heading, text="Search, add, update, inspect and delete GTU letter-grade student records.",
                 bg=self.colors["background"], fg=self.colors["muted"],
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 8))
        tk.Button(heading, text="← Back to Grade Analysis", command=self.show_grade_analysis,
                  bg="#E2EAF7", fg=self.colors["navy"], bd=0, padx=14, pady=8,
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(anchor="w", pady=(2, 0))

        filters = tk.Frame(self.page, bg=self.colors["background"])
        filters.pack(fill="x", pady=(0, 10))
        tk.Label(filters, text="Class", bg=self.colors["background"], fg=self.colors["muted"],
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 8))
        class_rows = self.fetch_classes()
        class_labels = {"All classes": None}
        for cid, cname, bname in class_rows:
            class_labels[f"{bname} / {cname}"] = cid
        class_var = tk.StringVar(value="All classes")
        class_box = ttk.Combobox(filters, textvariable=class_var, values=list(class_labels),
                                 state="readonly", width=32)
        class_box.pack(side="left", padx=(0, 14))

        search_row = tk.Frame(self.page, bg=self.colors["background"])
        search_row.pack(fill="x", pady=(0, 10))
        search_var = tk.StringVar()
        search_entry = tk.Entry(search_row, textvariable=search_var, font=("Segoe UI", 10),
                                bd=0, relief="flat", bg="white", fg=self.colors["text"])
        search_entry.pack(side="left", fill="x", expand=True, ipady=10, padx=(0, 8))
        table_panel = tk.Frame(self.page, bg="white", highlightbackground=self.colors["border"],
                               highlightthickness=1)
        table_panel.pack(fill="both", expand=True)
        tk.Label(table_panel, text="Grade Student Records  •  Ctrl/Shift to select multiple",
                 bg="white", fg=self.colors["navy"], font=("Segoe UI", 11, "bold")).pack(
                     anchor="w", padx=14, pady=(12, 8))
        tree = ttk.Treeview(table_panel, columns=("enroll", "name", "branch", "class", "mid", "end", "change"),
                            show="headings", selectmode="extended")
        columns = [("enroll", "Enrollment Number", 150), ("name", "Student Name", 220),
                   ("branch", "Branch", 180), ("class", "Class", 100),
                   ("mid", "Mid-Sem", 90), ("end", "End-Sem", 90),
                   ("change", "GP Change", 95)]
        for col, title, width in columns:
            tree.heading(col, text=title)
            tree.column(col, width=width, anchor="center" if col not in ("name", "branch") else "w")
        tree.pack(fill="both", expand=True, padx=14, pady=(0, 10))

        actions = tk.Frame(self.page, bg=self.colors["background"])
        actions.pack(fill="x", pady=(10, 0))
        tk.Button(actions, text="Search", command=lambda: load_records(), bg="#E2EAF7",
                  fg=self.colors["navy"], bd=0, padx=14, pady=9).pack(side="left", padx=(0, 7))
        tk.Button(actions, text="Import GTU CSV", command=self.import_grade_csv_dialog,
                  bg="#F1EAFE", fg=self.colors["purple"], bd=0, padx=14, pady=9).pack(side="left", padx=7)
        tk.Button(actions, text="+ Add Grade Student", command=lambda: self.grade_student_form(),
                  bg=self.colors["navy"], fg="white", bd=0, padx=14, pady=9).pack(side="left", padx=7)
        tk.Button(actions, text="Update Selected", command=lambda: self.edit_selected_grade(tree),
                  bg="#E2EAF7", fg=self.colors["navy"], bd=0, padx=14, pady=9).pack(side="left", padx=7)
        tk.Button(actions, text="View Stats", command=lambda: self.show_individual_grade_stats(tree),
                  bg="#E7F5EF", fg=self.colors["green"], bd=0, padx=14, pady=9).pack(side="left", padx=7)
        tk.Button(actions, text="Delete Selected", command=lambda: self.delete_selected(tree),
                  bg="#FCE8E8", fg=self.colors["danger"], bd=0, padx=14, pady=9).pack(side="right")

        def load_records(*_):
            for item in tree.get_children():
                tree.delete(item)
            connection = None
            try:
                connection = get_connection()
                cursor = connection.cursor()
                query = ("SELECT g.enrollment_no,g.name,b.branch_name,c.class_name,g.mid_grade,g.end_grade "
                         "FROM GradeData g JOIN Classes c ON g.class_id=c.class_id "
                         "JOIN Branches b ON c.branch_id=b.branch_id")
                conditions, params = [], []
                if class_labels[class_var.get()] is not None:
                    conditions.append("g.class_id=%s")
                    params.append(class_labels[class_var.get()])
                needle = search_var.get().strip()
                if needle:
                    conditions.append("(g.enrollment_no LIKE %s OR g.name LIKE %s)")
                    params.extend([f"%{needle}%", f"%{needle}%"])
                if conditions:
                    query += " WHERE " + " AND ".join(conditions)
                query += " ORDER BY g.enrollment_no"
                cursor.execute(query, tuple(params))
                rows = cursor.fetchall()
                cursor.close()
                connection.close()
                connection = None
                for enrollment, name, branch, class_name, mid, end in rows:
                    change = self.GTU_GRADE_POINTS[end] - self.GTU_GRADE_POINTS[mid]
                    tree.insert("", "end", values=(enrollment, name, branch, class_name, mid, end, f"{change:+d}"))
            except Error as error:
                messagebox.showerror("Database Error", str(error))
            finally:
                if connection and connection.is_connected():
                    connection.close()

        class_box.bind("<<ComboboxSelected>>", load_records)
        search_entry.bind("<KeyRelease>", load_records)
        tree.bind("<Double-1>", lambda _event: self.edit_selected_grade(tree))
        load_records()

    def grade_student_form(self, existing=None):
        """Add or update one GTU letter-grade student record."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Update GTU Grade Student" if existing else "Add GTU Grade Student")
        dialog.geometry("540x470")
        dialog.minsize(480, 420)
        dialog.resizable(True, True)
        dialog.configure(bg="white")
        tk.Label(dialog, text="GTU Grade Student Details", bg="white", fg=self.colors["navy"],
                 font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=24, pady=(22, 4))
        tk.Label(dialog, text="Enter the student's identity, class and letter grades.", bg="white",
                 fg=self.colors["muted"], font=("Segoe UI", 9)).pack(anchor="w", padx=24, pady=(0, 15))
        form = tk.Frame(dialog, bg="white")
        form.pack(fill="both", expand=True, padx=24)
        values = existing or ("", "", "AA", "AA", None)
        fields = {}
        for label, key, initial in [("Enrollment Number", "enrollment", values[0]),
                                    ("Student Name", "name", values[1])]:
            tk.Label(form, text=label, bg="white", fg=self.colors["text"],
                     font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(7, 3))
            entry = tk.Entry(form, font=("Segoe UI", 10), relief="solid", bd=1)
            entry.pack(fill="x", ipady=7)
            entry.insert(0, initial or "")
            fields[key] = entry
        class_rows = self.fetch_classes()
        class_options = {f"{branch} / {class_name}": cid for cid, class_name, branch in class_rows}
        tk.Label(form, text="Branch / Class", bg="white", fg=self.colors["text"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 3))
        class_var = tk.StringVar()
        class_box = ttk.Combobox(form, textvariable=class_var, values=list(class_options),
                                 state="readonly", font=("Segoe UI", 9))
        class_box.pack(fill="x", ipady=4)
        if existing:
            for label, cid in class_options.items():
                if cid == existing[4]:
                    class_var.set(label)
                    break
        elif getattr(self, "grade_analysis_class_id", None) is not None:
            for label, cid in class_options.items():
                if cid == self.grade_analysis_class_id:
                    class_var.set(label)
                    break
        grade_row = tk.Frame(form, bg="white")
        grade_row.pack(fill="x", pady=(12, 0))
        for label, key, initial in [("Mid-Sem Grade", "mid", values[2]),
                                    ("End-Sem Grade", "end", values[3])]:
            cell = tk.Frame(grade_row, bg="white")
            cell.pack(side="left", fill="x", expand=True, padx=(0, 12))
            tk.Label(cell, text=label, bg="white", fg=self.colors["text"],
                     font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
            var = tk.StringVar(value=initial or "AA")
            combo = ttk.Combobox(cell, textvariable=var, values=list(self.GTU_GRADE_POINTS),
                                 state="readonly", width=12)
            combo.pack(fill="x", ipady=4)
            fields[key] = var
        def save():
            enrollment = fields["enrollment"].get().strip()
            name = fields["name"].get().strip()
            mid_grade, end_grade = fields["mid"].get(), fields["end"].get()
            if not enrollment or not name or not class_var.get():
                messagebox.showwarning("Missing Details", "Fill in enrollment, name and branch/class.", parent=dialog)
                return
            if mid_grade not in self.GTU_GRADE_POINTS or end_grade not in self.GTU_GRADE_POINTS:
                messagebox.showwarning("Invalid Grade", "Select valid GTU grades for both exams.", parent=dialog)
                return
            connection = None
            try:
                connection = get_connection()
                cursor = connection.cursor()
                if existing:
                    cursor.execute("UPDATE GradeData SET enrollment_no=%s,name=%s,mid_grade=%s,end_grade=%s,class_id=%s WHERE enrollment_no=%s",
                                   (enrollment, name, mid_grade, end_grade, class_options[class_var.get()], existing[0]))
                else:
                    cursor.execute("INSERT INTO GradeData (enrollment_no,name,mid_grade,end_grade,class_id) VALUES (%s,%s,%s,%s,%s)",
                                   (enrollment, name, mid_grade, end_grade, class_options[class_var.get()]))
                connection.commit()
                cursor.close()
                connection.close()
                connection = None
                dialog.destroy()
                self.show_grade_management()
            except Error as error:
                if connection:
                    connection.rollback()
                messagebox.showerror("Save Failed", str(error), parent=dialog)
            finally:
                if connection and connection.is_connected():
                    connection.close()
        buttons = tk.Frame(dialog, bg="white")
        buttons.pack(fill="x", padx=24, pady=20)
        tk.Button(buttons, text="Save Grade Record", command=save, bg=self.colors["navy"],
                  fg="white", bd=0, padx=18, pady=10).pack(side="right")
        tk.Button(buttons, text="Cancel", command=dialog.destroy, bg="#F1F5F9",
                  fg=self.colors["text"], bd=0, padx=18, pady=10).pack(side="right", padx=8)
        dialog.bind("<Return>", lambda _e: save())
        dialog.bind("<Escape>", lambda _e: dialog.destroy())

    def edit_selected_grade(self, tree):
        selected = tree.selection()
        if not selected:
            messagebox.showwarning("Select Student", "Select a grade record to update.")
            return
        enrollment = str(tree.item(selected[0], "values")[0])
        connection = None
        try:
            connection = get_connection()
            cursor = connection.cursor()
            cursor.execute("SELECT enrollment_no,name,mid_grade,end_grade,class_id FROM GradeData WHERE enrollment_no=%s", (enrollment,))
            record = cursor.fetchone()
            cursor.close()
            connection.close()
            connection = None
            if record:
                self.grade_student_form(record)
        except Error as error:
            messagebox.showerror("Database Error", str(error))
        finally:
            if connection and connection.is_connected():
                connection.close()

    def show_individual_grade_stats(self, tree):
        selected = tree.selection()
        if not selected:
            messagebox.showwarning("Select Student", "Please select a student first.")
            return
        values = tree.item(selected[0], "values")
        enrollment = str(values[0])
        try:
            connection = get_connection()
            cursor = connection.cursor()
            cursor.execute("""SELECT g.name,g.mid_grade,g.end_grade,c.class_name,b.branch_name
                              FROM GradeData g JOIN Classes c ON g.class_id=c.class_id
                              JOIN Branches b ON c.branch_id=b.branch_id
                              WHERE g.enrollment_no=%s""", (enrollment,))
            record = cursor.fetchone()
            cursor.close()
            connection.close()
            if not record:
                return
            name, mid_grade, end_grade, class_name, branch_name = record
            mid_gp = self.GTU_GRADE_POINTS[mid_grade]
            end_gp = self.GTU_GRADE_POINTS[end_grade]
            change = end_gp - mid_gp
            connection = get_connection()
            cursor = connection.cursor()
            cursor.execute("""SELECT COUNT(*) FROM GradeData
                              WHERE class_id=(SELECT class_id FROM GradeData WHERE enrollment_no=%s)
                              AND (CASE mid_grade WHEN 'AA' THEN 10 WHEN 'AB' THEN 9 WHEN 'BB' THEN 8
                                   WHEN 'BC' THEN 7 WHEN 'CC' THEN 6 WHEN 'CD' THEN 5 WHEN 'DD' THEN 4 ELSE 0 END
                                  + CASE end_grade WHEN 'AA' THEN 10 WHEN 'AB' THEN 9 WHEN 'BB' THEN 8
                                   WHEN 'BC' THEN 7 WHEN 'CC' THEN 6 WHEN 'CD' THEN 5 WHEN 'DD' THEN 4 ELSE 0 END) > %s""",
                           (enrollment, mid_gp + end_gp))
            ahead = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM GradeData WHERE class_id=(SELECT class_id FROM GradeData WHERE enrollment_no=%s)", (enrollment,))
            class_count = cursor.fetchone()[0]
            cursor.close()
            connection.close()
            rank = ahead + 1

            dialog = tk.Toplevel(self.root)
            dialog.title("Individual GTU Grade Analysis")
            dialog.geometry("650x560")
            dialog.minsize(500, 430)
            dialog.resizable(True, True)
            dialog.configure(bg="white")
            outer = tk.Frame(dialog, bg="white")
            outer.pack(fill="both", expand=True)
            canvas = tk.Canvas(outer, bg="white", highlightthickness=0)
            scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
            canvas.configure(yscrollcommand=scrollbar.set)
            scrollbar.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)
            content = tk.Frame(canvas, bg="white")
            window = canvas.create_window((0, 0), window=content, anchor="nw")
            content.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
            canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
            tk.Label(content, text=name, bg="white", fg=self.colors["navy"],
                     font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=25, pady=(22, 4))
            tk.Label(content, text=f"{enrollment}  •  {branch_name} / {class_name}", bg="white",
                     fg=self.colors["muted"], font=("Segoe UI", 9)).pack(anchor="w", padx=25, pady=(0, 16))
            details = [
                ("Mid-sem grade", f"{mid_grade} ({mid_gp}/10 grade points)"),
                ("End-sem grade", f"{end_grade} ({end_gp}/10 grade points)"),
                ("Average of both exams", f"{(mid_gp+end_gp)/2:.2f}/10"),
                ("Grade-point change", f"{change:+d} points"),
                ("Performance movement", "Improved" if change > 0 else "Declined" if change < 0 else "Unchanged"),
                ("Class standing", f"Rank {rank} of {class_count} (by combined grade points)"),
            ]
            for label, value in details:
                row = tk.Frame(content, bg="#F3F6FB")
                row.pack(fill="x", padx=22, pady=5)
                tk.Label(row, text=label, bg="#F3F6FB", fg=self.colors["muted"],
                         font=("Segoe UI", 9), anchor="w").pack(side="left", padx=12, pady=11)
                tk.Label(row, text=value, bg="#F3F6FB", fg=self.colors["navy"],
                         font=("Segoe UI", 9, "bold"), anchor="e").pack(side="right", padx=12, pady=11)
        except Error as error:
            messagebox.showerror("Database Error", str(error))


    def refresh_current_page(self):
        current = self.page_title.cget("text")
        if current == "Student Records": self.show_students()
        elif current == "GTU Grade Analysis": self.show_grade_analysis()
        elif current == "GTU Student Management": self.show_grade_management()
        elif current == "Statistical Analysis": self.show_analysis()
        elif current == "Branches & Classes": self.show_structure()
        else: self.show_dashboard()


# =========================================================
# PROGRAM ENTRY POINT
# =========================================================
if __name__ == "__main__":
    try:
        # Enable native-resolution rendering before Tk creates any windows.
        enable_windows_dpi_awareness()
        initialize_database()
        root = tk.Tk()
        app = StudentAnalysisApp(root)
        root.mainloop()
    except Error as error:
        messagebox.showerror(
            "MySQL Connection Error",
            f"Could not connect to MySQL.\n\n{error}\n\n"
            "Check that MySQL is running and your DB_CONFIG credentials are correct."
        )
