#!/usr/bin/env python3
"""
Billing & Invoice Management System (Tkinter + SQLite + ReportLab)
Single-file application.

Features implemented:
- Create invoices with multiple items
- Auto-calculate subtotal, GST, and total
- Save invoices and items to SQLite database
- Generate a professional PDF invoice using ReportLab
- View simple daily/monthly sales reports (summary)
- Basic shop settings (name, address, GSTIN) stored in DB

Dependencies:
- Python 3.8+
- reportlab (pip install reportlab)

Run: python billing_system_tkinter.py

Note: This is a single-file demo - you can extend it (customer DB, product DB, QR code, printing, etc.)
"""

import os
import sqlite3
import tempfile
import datetime
from decimal import Decimal, ROUND_HALF_UP
from tkinter import (
    Tk, Label, Entry, Button, StringVar, IntVar, DoubleVar, Toplevel, Menu,
    Frame, LEFT, RIGHT, END, W, E, N, S, messagebox, filedialog
)
from tkinter.ttk import Treeview, Combobox, Notebook

# ReportLab for PDF generation
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

DB_FILE = os.path.join(os.path.dirname(__file__), "billing_db.sqlite3")

# ---------- Utilities ----------

def money(x):
    """Round monetary value to 2 decimals using bankers rounding-ish approach."""
    return float(Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

# ---------- Database ----------

def init_db(conn: sqlite3.Connection):
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS invoices (
            invoice_no INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            customer_name TEXT,
            customer_phone TEXT,
            subtotal REAL,
            gst_amount REAL,
            total_amount REAL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_no INTEGER,
            item_name TEXT,
            quantity INTEGER,
            price REAL,
            gst_percent REAL,
            line_total REAL,
            FOREIGN KEY(invoice_no) REFERENCES invoices(invoice_no)
        )
        """
    )
    conn.commit()


def get_setting(conn, key, default=""):
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
    r = cur.fetchone()
    return r[0] if r else default


def set_setting(conn, key, value):
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO settings(key, value) VALUES(?,?)", (key, value))
    conn.commit()

# ---------- PDF Generation ----------


def generate_invoice_pdf(invoice_data, items, filename, shop_meta):
    """Generate a PDF invoice using ReportLab."""
    doc = SimpleDocTemplate(filename, pagesize=A4, rightMargin=20*mm, leftMargin=20*mm, topMargin=20*mm, bottomMargin=20*mm)
    styles = getSampleStyleSheet()
    story = []

    shopname = shop_meta.get("shop_name", "Your Shop Name")
    address = shop_meta.get("address", "Address line 1\nCity - PIN")
    gstin = shop_meta.get("gstin", "-")

    header = Paragraph(f"<b>{shopname}</b>", styles['Title'])
    story.append(header)
    story.append(Paragraph(address.replace('\n', '<br/>'), styles['Normal']))
    story.append(Paragraph(f"GSTIN: {gstin}", styles['Normal']))
    story.append(Spacer(1, 6))

    inv_info = (
        f"<b>Invoice No:</b> {invoice_data['invoice_no']} &nbsp;&nbsp;&nbsp;"
        f"<b>Date:</b> {invoice_data['date']}"
    )
    story.append(Paragraph(inv_info, styles['Normal']))
    story.append(Paragraph(f"<b>Customer:</b> {invoice_data.get('customer_name','')}", styles['Normal']))
    if invoice_data.get('customer_phone'):
        story.append(Paragraph(f"<b>Phone:</b> {invoice_data.get('customer_phone')}", styles['Normal']))
    story.append(Spacer(1, 12))

    # Table data
    table_data = [["Item", "Qty", "Price", "GST%", "Line Total"]]
    for it in items:
        table_data.append([
            it['item_name'],
            str(it['quantity']),
            f"{money(it['price']):.2f}",
            f"{money(it['gst_percent']):.2f}",
            f"{money(it['line_total']):.2f}"
        ])

    # Totals
    table_data.append(["", "", "", "Subtotal:", f"{money(invoice_data['subtotal']):.2f}"])
    table_data.append(["", "", "", "GST:", f"{money(invoice_data['gst_amount']):.2f}"])
    table_data.append(["", "", "", "Grand Total:", f"{money(invoice_data['total_amount']):.2f}"])

    t = Table(table_data, colWidths=[80*mm, 20*mm, 25*mm, 20*mm, 30*mm])
    t.setStyle(TableStyle([
        ("GRID", (0,0), (-1,-4), 0.25, colors.grey),
        ("BACKGROUND", (0,0), (-1,0), colors.lightgrey),
        ("ALIGN", (1,1), (-1,-1), "CENTER"),
        ("ALIGN", (0,0), (0,-1), "LEFT"),
        ("SPAN", (0, -3), (3, -3)),
        ("SPAN", (0, -2), (3, -2)),
        ("SPAN", (0, -1), (3, -1)),
        ("VALIGN", (0,0), (-1,-1), 'MIDDLE')
    ]))
    story.append(t)
    story.append(Spacer(1,12))
    story.append(Paragraph("Thank you for your business!", styles['Normal']))

    doc.build(story)

# ---------- Application ----------

class BillingApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Billing & Invoice Management System")
        self.conn = sqlite3.connect(DB_FILE)
        init_db(self.conn)

        # Shop metadata
        self.shop_meta = {
            'shop_name': get_setting(self.conn, 'shop_name', 'My Shop'),
            'address': get_setting(self.conn, 'address', 'Address Line'),
            'gstin': get_setting(self.conn, 'gstin', '')
        }

        self.create_menu()
        self.create_widgets()

    def create_menu(self):
        menubar = Menu(self.root)
        filem = Menu(menubar, tearoff=0)
        filem.add_command(label="Shop Settings", command=self.open_settings)
        filem.add_separator()
        filem.add_command(label="Exit", command=self.root.quit)
        menubar.add_cascade(label="File", menu=filem)

        repm = Menu(menubar, tearoff=0)
        repm.add_command(label="Daily Report", command=lambda: self.open_report('daily'))
        repm.add_command(label="Monthly Report", command=lambda: self.open_report('monthly'))
        menubar.add_cascade(label="Reports", menu=repm)

        self.root.config(menu=menubar)

    def create_widgets(self):
        nb = Notebook(self.root)
        nb.pack(fill='both', expand=True)

        frame_invoice = Frame(nb)
        frame_reports = Frame(nb)

        nb.add(frame_invoice, text='Create Invoice')
        nb.add(frame_reports, text='Reports')

        # --- Invoice Tab ---
        # Customer info
        Label(frame_invoice, text="Customer Name").grid(row=0, column=0, sticky=W, padx=5, pady=3)
        self.customer_name_var = StringVar()
        Entry(frame_invoice, textvariable=self.customer_name_var).grid(row=0, column=1, sticky=W+E, padx=5)

        Label(frame_invoice, text="Phone").grid(row=0, column=2, sticky=W, padx=5)
        self.customer_phone_var = StringVar()
        Entry(frame_invoice, textvariable=self.customer_phone_var).grid(row=0, column=3, sticky=W+E, padx=5)

        Label(frame_invoice, text="Date (YYYY-MM-DD)").grid(row=1, column=0, sticky=W, padx=5)
        self.date_var = StringVar(value=datetime.date.today().isoformat())
        Entry(frame_invoice, textvariable=self.date_var).grid(row=1, column=1, sticky=W+E, padx=5)

        # Items area
        items_frame = Frame(frame_invoice)
        items_frame.grid(row=2, column=0, columnspan=4, padx=5, pady=8, sticky=W+E)

        Label(items_frame, text="Item Name").grid(row=0, column=0, sticky=W)
        Label(items_frame, text="Qty").grid(row=0, column=1, sticky=W)
        Label(items_frame, text="Price").grid(row=0, column=2, sticky=W)
        Label(items_frame, text="GST% (e.g. 18)").grid(row=0, column=3, sticky=W)

        self.item_name_var = StringVar()
        self.qty_var = IntVar(value=1)
        self.price_var = DoubleVar(value=0.0)
        self.gst_var = DoubleVar(value=18.0)

        Entry(items_frame, textvariable=self.item_name_var, width=40).grid(row=1, column=0, sticky=W)
        Entry(items_frame, textvariable=self.qty_var, width=8).grid(row=1, column=1)
        Entry(items_frame, textvariable=self.price_var, width=12).grid(row=1, column=2)
        Entry(items_frame, textvariable=self.gst_var, width=8).grid(row=1, column=3)

        Button(items_frame, text="Add Item", command=self.add_item).grid(row=1, column=4, padx=6)
        Button(items_frame, text="Remove Selected", command=self.remove_selected_item).grid(row=1, column=5, padx=6)

        # Treeview for items
        self.tree = Treeview(items_frame, columns=("qty","price","gst","total"), show='headings', height=8)
        self.tree.heading('qty', text='Qty')
        self.tree.heading('price', text='Price')
        self.tree.heading('gst', text='GST%')
        self.tree.heading('total', text='Line Total')
        self.tree.column('qty', width=50, anchor='center')
        self.tree.column('price', width=80, anchor='e')
        self.tree.column('gst', width=60, anchor='center')
        self.tree.column('total', width=100, anchor='e')
        self.tree.grid(row=2, column=0, columnspan=6, pady=8, sticky=W+E)

        # Totals display
        totals_frame = Frame(frame_invoice)
        totals_frame.grid(row=3, column=0, columnspan=4, sticky=E, padx=10)

        Label(totals_frame, text="Subtotal:").grid(row=0, column=0, sticky=E)
        self.subtotal_var = DoubleVar(value=0.0)
        Label(totals_frame, textvariable=self.subtotal_var).grid(row=0, column=1, sticky=E, padx=6)

        Label(totals_frame, text="GST Total:").grid(row=1, column=0, sticky=E)
        self.gst_total_var = DoubleVar(value=0.0)
        Label(totals_frame, textvariable=self.gst_total_var).grid(row=1, column=1, sticky=E, padx=6)

        Label(totals_frame, text="Grand Total:").grid(row=2, column=0, sticky=E)
        self.grand_total_var = DoubleVar(value=0.0)
        Label(totals_frame, textvariable=self.grand_total_var).grid(row=2, column=1, sticky=E, padx=6)

        Button(frame_invoice, text="Save Invoice (DB & PDF)", command=self.save_invoice).grid(row=4, column=2, pady=8)
        Button(frame_invoice, text="Clear", command=self.clear_invoice).grid(row=4, column=3)

        # Keep a simple in-memory list of items until saved
        self._items = []

        # --- Reports Tab ---
        rp = frame_reports
        Label(rp, text="Reports: Choose a date or month and click Generate").pack(pady=6)

        Label(rp, text="Date (YYYY-MM-DD) or leave blank for today").pack()
        self.report_date_var = StringVar()
        Entry(rp, textvariable=self.report_date_var).pack()
        Button(rp, text="Generate Daily Report", command=lambda: self.open_report('daily')).pack(pady=6)

        Label(rp, text="Month (YYYY-MM) e.g. 2025-10").pack()
        self.report_month_var = StringVar()
        Entry(rp, textvariable=self.report_month_var).pack()
        Button(rp, text="Generate Monthly Report", command=lambda: self.open_report('monthly')).pack(pady=6)

    # ---------- Item operations ----------
    def add_item(self):
        name = self.item_name_var.get().strip()
        qty = int(self.qty_var.get())
        price = float(self.price_var.get())
        gst = float(self.gst_var.get())
        if not name:
            messagebox.showwarning("Missing", "Please enter item name")
            return
        if qty <= 0 or price < 0:
            messagebox.showwarning("Invalid", "Quantity must be > 0 and price >= 0")
            return
        # Line total including GST
        line_net = money(qty * price)
        line_gst = money(line_net * gst / 100.0)
        line_total = money(line_net + line_gst)
        item = {
            'item_name': name,
            'quantity': qty,
            'price': price,
            'gst_percent': gst,
            'line_total': line_total
        }
        self._items.append(item)
        self.tree.insert('', 'end', values=(qty, f"{money(price):.2f}", f"{money(gst):.2f}", f"{money(line_total):.2f}"), text=name)
        # store item name in tree item's "iid" text is not ideal - but we'll manage mapping by index
        self.update_totals()
        # clear inputs
        self.item_name_var.set("")
        self.qty_var.set(1)
        self.price_var.set(0.0)
        self.gst_var.set(18.0)

    def remove_selected_item(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select", "Please select an item to remove")
            return
        # Determine which index in _items corresponds to selection - match by displayed values
        for s in sel:
            vals = self.tree.item(s, 'values')
            # find a matching item in _items
            for i, it in enumerate(self._items):
                if (str(it['quantity']) == str(vals[0]) and
                    f"{money(it['price']):.2f}" == vals[1] and
                    f"{money(it['gst_percent']):.2f}" == vals[2] and
                    f"{money(it['line_total']):.2f}" == vals[3]):
                    # remove
                    del self._items[i]
                    break
            self.tree.delete(s)
        self.update_totals()

    def update_totals(self):
        subtotal = 0.0
        gst_total = 0.0
        for it in self._items:
            # derive net (price * qty) and gst
            net = money(it['price'] * it['quantity'])
            gst_amt = money(net * it['gst_percent'] / 100.0)
            subtotal += net
            gst_total += gst_amt
        grand = subtotal + gst_total
        self.subtotal_var.set(money(subtotal))
        self.gst_total_var.set(money(gst_total))
        self.grand_total_var.set(money(grand))

    # ---------- Invoice persistence ----------
    def save_invoice(self):
        if not self._items:
            messagebox.showwarning("No items", "Please add at least one item before saving the invoice")
            return
        date = self.date_var.get().strip()
        try:
            # validate date
            _d = datetime.date.fromisoformat(date)
        except Exception:
            messagebox.showwarning("Invalid date", "Please enter date in YYYY-MM-DD format")
            return
        customer = self.customer_name_var.get().strip()
        phone = self.customer_phone_var.get().strip()

        subtotal = money(sum(money(it['price'] * it['quantity']) for it in self._items))
        gst_amount = money(sum(money(it['price'] * it['quantity']) * it['gst_percent'] / 100.0 for it in self._items))
        total_amount = money(subtotal + gst_amount)

        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO invoices(date, customer_name, customer_phone, subtotal, gst_amount, total_amount) VALUES(?,?,?,?,?,?)",
            (date, customer, phone, subtotal, gst_amount, total_amount)
        )
        invoice_no = cur.lastrowid
        for it in self._items:
            cur.execute(
                "INSERT INTO items(invoice_no, item_name, quantity, price, gst_percent, line_total) VALUES(?,?,?,?,?,?)",
                (invoice_no, it['item_name'], it['quantity'], it['price'], it['gst_percent'], it['line_total'])
            )
        self.conn.commit()

        # Ask where to save PDF
        default_filename = f"invoice_{invoice_no}.pdf"
        fpath = filedialog.asksaveasfilename(defaultextension='.pdf', initialfile=default_filename,
                                             filetypes=[('PDF files','*.pdf')])
        if fpath:
            inv_data = {
                'invoice_no': invoice_no,
                'date': date,
                'customer_name': customer,
                'customer_phone': phone,
                'subtotal': subtotal,
                'gst_amount': gst_amount,
                'total_amount': total_amount
            }
            # regenerate items structure for PDF
            items_for_pdf = []
            cur.execute("SELECT item_name, quantity, price, gst_percent, line_total FROM items WHERE invoice_no=?", (invoice_no,))
            for row in cur.fetchall():
                items_for_pdf.append({
                    'item_name': row[0],
                    'quantity': row[1],
                    'price': row[2],
                    'gst_percent': row[3],
                    'line_total': row[4]
                })
            try:
                generate_invoice_pdf(inv_data, items_for_pdf, fpath, self.shop_meta)
                messagebox.showinfo("Saved", f"Invoice {invoice_no} saved to {fpath}")
                # Try to open the PDF (best-effort)
                try:
                    if os.name == 'nt':
                        os.startfile(fpath)
                    else:
                        # macOS / linux
                        import subprocess
                        subprocess.Popen(["xdg-open" if os.name=='posix' else 'open', fpath])
                except Exception:
                    pass
            except Exception as e:
                messagebox.showerror("PDF Error", f"Failed to create PDF: {e}")
        else:
            messagebox.showinfo("Saved", f"Invoice {invoice_no} saved to database (no PDF) ")

        self.clear_invoice()

    def clear_invoice(self):
        self.customer_name_var.set("")
        self.customer_phone_var.set("")
        self.date_var.set(datetime.date.today().isoformat())
        self._items.clear()
        for r in self.tree.get_children():
            self.tree.delete(r)
        self.update_totals()

    # ---------- Reports ----------
    def open_report(self, mode):
        cur = self.conn.cursor()
        if mode == 'daily':
            date = self.report_date_var.get().strip() or datetime.date.today().isoformat()
            try:
                _d = datetime.date.fromisoformat(date)
            except Exception:
                messagebox.showwarning("Invalid date", "Please enter date in YYYY-MM-DD format")
                return
            cur.execute("SELECT COUNT(*), SUM(total_amount), SUM(gst_amount) FROM invoices WHERE date = ?", (date,))
            r = cur.fetchone()
            count, total_sum, gst_sum = r[0], r[1] or 0.0, r[2] or 0.0
            msg = f"Daily Report for {date}\nTotal invoices: {count}\nTotal Sales: {money(total_sum):.2f}\nGST Collected: {money(gst_sum):.2f}"
            messagebox.showinfo("Daily Report", msg)
        elif mode == 'monthly':
            month = self.report_month_var.get().strip()
            if not month:
                messagebox.showwarning("Missing", "Please enter month in YYYY-MM format")
                return
            # naive month filter on date string
            prefix = month + "-"
            cur.execute("SELECT COUNT(*), SUM(total_amount), SUM(gst_amount) FROM invoices WHERE date LIKE ?", (prefix + '%',))
            r = cur.fetchone()
            count, total_sum, gst_sum = r[0], r[1] or 0.0, r[2] or 0.0
            msg = f"Monthly Report for {month}\nTotal invoices: {count}\nTotal Sales: {money(total_sum):.2f}\nGST Collected: {money(gst_sum):.2f}"
            messagebox.showinfo("Monthly Report", msg)

    # ---------- Settings ----------
    def open_settings(self):
        win = Toplevel(self.root)
        win.title("Shop Settings")

        Label(win, text="Shop Name").grid(row=0, column=0, sticky=W, padx=6, pady=4)
        sname = StringVar(value=self.shop_meta.get('shop_name',''))
        Entry(win, textvariable=sname, width=40).grid(row=0, column=1)

        Label(win, text="Address (\n for new line)").grid(row=1, column=0, sticky=W, padx=6, pady=4)
        saddr = StringVar(value=self.shop_meta.get('address',''))
        Entry(win, textvariable=saddr, width=40).grid(row=1, column=1)

        Label(win, text="GSTIN").grid(row=2, column=0, sticky=W, padx=6, pady=4)
        sgstin = StringVar(value=self.shop_meta.get('gstin',''))
        Entry(win, textvariable=sgstin, width=40).grid(row=2, column=1)

        def save():
            self.shop_meta['shop_name'] = sname.get().strip() or 'My Shop'
            self.shop_meta['address'] = saddr.get().strip() or ''
            self.shop_meta['gstin'] = sgstin.get().strip() or ''
            set_setting(self.conn, 'shop_name', self.shop_meta['shop_name'])
            set_setting(self.conn, 'address', self.shop_meta['address'])
            set_setting(self.conn, 'gstin', self.shop_meta['gstin'])
            messagebox.showinfo("Saved", "Settings saved")
            win.destroy()

        Button(win, text="Save", command=save).grid(row=3, column=1, sticky=E, pady=8)


if __name__ == '__main__':
    root = Tk()
    app = BillingApp(root)
    root.mainloop()
