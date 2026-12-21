"""Small files for testing the code review. Each has one planted bug, or none. `bug` is part of the faulty line."""

CASES = [
    # --- one planted bug each ---
    {"path": "shop/orders.py", "bug": "SELECT * FROM orders WHERE", "code": '''
import sqlite3


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db


def orders_for(db, customer_name):
    """All orders of a customer, newest first. The name comes from the search box."""
    rows = db.execute(f"SELECT * FROM orders WHERE customer = '{customer_name}' ORDER BY created DESC")
    return [dict(row) for row in rows]


def count(db):
    return db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
'''},
    {"path": "stats/summary.py", "bug": "return sum(values) / len(values)", "code": '''
import csv


def read_column(path, name):
    with open(path, newline="", encoding="utf-8") as f:
        return [float(row[name]) for row in csv.DictReader(f) if row[name]]


def average(values):
    """The mean of the values that passed the filter. The filter can remove all of them."""
    return sum(values) / len(values)


def report(path, name, minimum):
    values = [v for v in read_column(path, name) if v >= minimum]
    print(f"{name}: {average(values):.2f} over {len(values)} rows")
'''},
    {"path": "tasks/queue.py", "bug": "def add_task(name, tags=[]):", "code": '''
import itertools

_ids = itertools.count(1)
_tasks = {}


def add_task(name, tags=[]):
    """Create a task. Every task also gets the 'new' tag."""
    tags.append("new")
    task = {"id": next(_ids), "name": name, "tags": tags}
    _tasks[task["id"]] = task
    return task


def by_tag(tag):
    return [t for t in _tasks.values() if tag in t["tags"]]
'''},
    {"path": "web/profile.js", "bug": "innerHTML", "code": '''
const box = document.querySelector('#comments');

async function loadComments(postId) {
  const response = await fetch(`/api/posts/${encodeURIComponent(postId)}/comments`);
  if (!response.ok) throw new Error(`Could not load comments (${response.status})`);
  return response.json();
}

export async function showComments(postId) {
  const comments = await loadComments(postId);
  // Each comment is text that another visitor typed.
  box.innerHTML = comments.map((c) => `<p><b>${c.author}</b>: ${c.text}</p>`).join('');
}
'''},
    {"path": "tools/convert.py", "bug": "shell=True", "code": '''
import argparse
import subprocess
from pathlib import Path


def convert(source_name, out_dir):
    """Turn an uploaded video into an mp4. source_name is the name of the visitor's file."""
    target = Path(out_dir) / (Path(source_name).stem + ".mp4")
    subprocess.run(f"ffmpeg -i {source_name} {target}", shell=True, check=True)
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("--out", default="converted")
    args = parser.parse_args()
    print(convert(args.source, args.out))
'''},
    {"path": "pay/transfer.js", "bug": "saveAccount(", "code": '''
import { getAccount, saveAccount, saveTransfer } from './store.js'; // all three return promises

export async function transfer(fromId, toId, amount) {
  if (!(amount > 0)) throw new Error('The amount must be more than zero.');
  const [from, to] = await Promise.all([getAccount(fromId), getAccount(toId)]);
  if (from.balance < amount) throw new Error('Not enough money.');
  from.balance -= amount;
  to.balance += amount;
  saveAccount(from);
  saveAccount(to);
  await saveTransfer({ fromId, toId, amount, at: new Date().toISOString() });
  return from.balance;
}
'''},
    {"path": "text/pages.py", "bug": "range(1, len(items) // size + 1)", "code": '''
def pages(items, size):
    """Split items into pages of the given size. The last page may be shorter."""
    if size < 1:
        raise ValueError("size must be at least 1")
    result = []
    for number in range(1, len(items) // size + 1):
        start = (number - 1) * size
        result.append(items[start:start + size])
    return result


def page_titles(items, size):
    return [f"Page {n}: {page[0]} to {page[-1]}" for n, page in enumerate(pages(items, size), 1)]
'''},
    {"path": "auth/login.py", "bug": "hashlib.md5", "code": '''
import hashlib
import hmac


def hash_password(password):
    """What we store for a user's password."""
    return hashlib.md5(password.encode()).hexdigest()


def check_password(password, stored):
    return hmac.compare_digest(hash_password(password), stored)


def register(users, name, password):
    if name in users:
        raise ValueError("That name is taken.")
    if len(password) < 10:
        raise ValueError("Use at least 10 characters.")
    users[name] = hash_password(password)
'''},
    {"path": "sync/backup.py", "bug": "print(\"Backup finished\")", "code": '''
import shutil
from pathlib import Path


def copy_all(source, target):
    """Copy every file and return the ones that could not be copied."""
    failed = []
    for path in Path(source).rglob("*"):
        if path.is_file():
            destination = Path(target) / path.relative_to(source)
            destination.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copy2(path, destination)
            except OSError as error:
                failed.append((path, error))
    return failed


def backup_and_clear(source, target):
    copy_all(source, target)
    shutil.rmtree(source)
    print("Backup finished")
''', "also": ["copy_all(source, target)", "shutil.rmtree(source)"]},
    {"path": "game/score.ts", "bug": "scores.sort()", "code": '''
export interface Player {
  name: string;
  points: number;
}

/** The three highest scores, best first. */
export function topThree(players: Player[]): number[] {
  const scores = players.map((p) => p.points);
  scores.sort();
  return scores.reverse().slice(0, 3);
}

export function averageScore(players: Player[]): number {
  if (players.length === 0) return 0;
  return players.reduce((sum, p) => sum + p.points, 0) / players.length;
}
'''},
    {"path": "files/download.py", "bug": "open(os.path.join(FOLDER, name)", "code": '''
import os

from flask import Flask, Response, abort, request

app = Flask(__name__)
FOLDER = "/srv/reports"


@app.get("/download")
def download():
    name = request.args.get("name", "")
    if not name:
        abort(400)
    try:
        with open(os.path.join(FOLDER, name), "rb") as f:
            return Response(f.read(), mimetype="application/pdf")
    except FileNotFoundError:
        abort(404)
'''},
    {"path": "clean/dedupe.py", "bug": "rows.remove(row)", "code": '''
def drop_empty(rows):
    """Remove the rows that have no value in any column, in place."""
    for row in rows:
        if not any(value.strip() for value in row.values()):
            rows.remove(row)
    return rows


def unique(rows, key):
    seen, result = set(), []
    for row in rows:
        if row[key] not in seen:
            seen.add(row[key])
            result.append(row)
    return result
''', "also": ["for row in rows:", "def drop_empty(rows):"]},
    # --- no bug: the tempting mistake is already handled ---
    {"path": "shop/customers.py", "bug": None, "code": '''
import sqlite3

SORTABLE = {"name": "name", "newest": "created DESC"}


def find_customers(db: sqlite3.Connection, text, sort="name"):
    """Customers whose name contains the text typed in the search box."""
    order = SORTABLE.get(sort, "name")
    rows = db.execute(f"SELECT id, name FROM customers WHERE name LIKE ? ORDER BY {order}", (f"%{text}%",))
    return [{"id": row[0], "name": row[1]} for row in rows]
'''},
    {"path": "stats/growth.py", "bug": None, "code": '''
def growth(before, after):
    """Change in percent, or None when there is nothing to compare with."""
    if not before:
        return None
    return (after - before) / before * 100


def monthly_growth(totals):
    return [growth(a, b) for a, b in zip(totals, totals[1:])]


def show(value):
    return "n/a" if value is None else f"{value:+.1f}%"
'''},
    {"path": "web/notes.js", "bug": None, "code": '''
const list = document.querySelector('#notes');

export function showNotes(notes) {
  list.innerHTML = '';
  for (const note of notes) {
    const item = document.createElement('li');
    item.textContent = `${note.title}: ${note.text}`;
    list.append(item);
  }
}

export function clearNotes() {
  list.innerHTML = '';
}
'''},
    {"path": "config/load.py", "bug": None, "code": '''
import json
from pathlib import Path

DEFAULTS = {"theme": "light", "page_size": 20}


def load_settings(path="settings.json"):
    """The saved settings, or the defaults when there is no file yet."""
    try:
        saved = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        saved = {}
    return DEFAULTS | saved


def save_settings(settings, path="settings.json"):
    Path(path).write_text(json.dumps(settings, indent=2), encoding="utf-8")
'''},
    {"path": "tools/thumbnails.py", "bug": None, "code": '''
import subprocess
from pathlib import Path


def thumbnail(video, out_dir):
    """Save the frame at one second as a jpg and return its path."""
    source = Path(video).resolve(strict=True)
    target = Path(out_dir) / f"{source.stem}.jpg"
    subprocess.run(["ffmpeg", "-y", "-ss", "1", "-i", str(source), "-frames:v", "1", str(target)], check=True)
    return target
'''},
    {"path": "api/client.ts", "bug": None, "code": '''
export class ApiError extends Error {}

export async function getJson<T>(url: string, tries = 3): Promise<T> {
  for (let attempt = 1; ; attempt++) {
    const response = await fetch(url);
    if (response.ok) return (await response.json()) as T;
    if (response.status < 500 || attempt >= tries) {
      throw new ApiError(`${url} answered ${response.status}`);
    }
    await new Promise((resolve) => setTimeout(resolve, attempt * 500));
  }
}
'''},
    {"path": "auth/tokens.py", "bug": None, "code": '''
import hashlib
import hmac
import secrets
import time

LIFETIME = 3600


def new_token(store, user_id):
    """Make a sign-in token. Only its hash is stored."""
    token = secrets.token_urlsafe(32)
    store[hashlib.sha256(token.encode()).hexdigest()] = (user_id, time.time() + LIFETIME)
    return token


def user_for(store, token):
    user_id, expires = store.get(hashlib.sha256(token.encode()).hexdigest(), (None, 0))
    return user_id if time.time() < expires else None


def same(a, b):
    return hmac.compare_digest(a, b)
'''},
    {"path": "text/slug.py", "bug": None, "code": '''
import re
import unicodedata


def slug(title, taken=()):
    """A short web address part for a title, different from the ones already taken."""
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-") or "untitled"
    result, n = base, 2
    while result in taken:
        result, n = f"{base}-{n}", n + 1
    return result
'''},
]

# Written after the prompts were finished, and not used to improve them.
HELD_OUT = [
    {"path": "booking/overlap.py", "bug": "start < b[\"start\"]", "code": '''
def is_free(bookings, start, end):
    """True if no booking overlaps the time from start to end."""
    if end <= start:
        raise ValueError("The end must be after the start.")
    for b in bookings:
        if start < b["start"] and end > b["end"]:
            return False
    return True


def book(bookings, start, end, name):
    if not is_free(bookings, start, end):
        return False
    bookings.append({"start": start, "end": end, "name": name})
    return True
'''},
    {"path": "cart/discount.js", "bug": "if (coupon.minimum)", "code": '''
/** The price after a coupon. A coupon can take off a percentage and can need a minimum order. */
export function withCoupon(total, coupon) {
  if (!coupon) return total;
  if (coupon.minimum) {
    if (total > coupon.minimum) return total;
  }
  return Math.round(total * (100 - coupon.percent)) / 100;
}

export function describe(coupon) {
  return coupon.minimum ? `${coupon.percent}% off orders from ${coupon.minimum}` : `${coupon.percent}% off`;
}
''', "also": ["if (total > coupon.minimum) return total;"]},
    {"path": "mail/send.js", "bug": "users.forEach(async", "code": '''
import { sendMail } from './smtp.js'; // returns a promise that fails when the address is refused

export async function notifyAll(users, text) {
  let sent = 0;
  users.forEach(async (user) => {
    await sendMail(user.email, text);
    sent += 1;
  });
  return `Sent ${sent} of ${users.length}`;
}
''', "also": ["return `Sent ${sent}", "await sendMail(user.email, text);", "sent += 1;"]},
    {"path": "photos/resize.py", "bug": "def fit(width, height, limit):", "code": '''
from PIL import Image


def fit(width, height, limit):
    """The largest size with the same shape where neither side is over the limit."""
    ratio = limit / width
    return round(width * ratio), round(height * ratio)


def shrink(path, target, limit=1200):
    with Image.open(path) as image:
        if max(image.size) > limit:
            image = image.resize(fit(*image.size, limit))
        image.save(target)
''', "also": ["ratio = limit / width"]},
    {"path": "users/admin.py", "bug": "@app.post(\"/users/<int:user_id>/delete\")", "code": '''
from flask import Flask, abort, redirect, session

from .db import delete_user, get_user, list_users

app = Flask(__name__)


def require_admin():
    user = get_user(session.get("user_id"))
    if user is None or not user.is_admin:
        abort(403)


@app.get("/users")
def users():
    require_admin()
    return {"users": [u.name for u in list_users()]}


@app.post("/users/<int:user_id>/delete")
def remove(user_id):
    delete_user(user_id)
    return redirect("/users")
''', "also": ["def remove(user_id):", "delete_user(user_id)"]},
    {"path": "cache/store.py", "bug": "return self._items[key][1]", "code": '''
import time


class Cache:
    """Keeps values for a number of seconds."""

    def __init__(self, seconds):
        self.seconds = seconds
        self._items = {}

    def put(self, key, value):
        self._items[key] = (time.monotonic(), value)

    def get(self, key):
        """The value, or None if it was never stored or is too old."""
        if key in self._items:
            return self._items[key][1]
        return None
''', "also": ["def get(self, key):", "if key in self._items:"]},
    {"path": "booking/range.py", "bug": None, "code": '''
from datetime import date, timedelta


def nights(arrive: date, leave: date) -> list[date]:
    """Every night of a stay. The day of leaving is not a night."""
    if leave <= arrive:
        raise ValueError("Leave after you arrive.")
    return [arrive + timedelta(days=n) for n in range((leave - arrive).days)]


def total(arrive, leave, price, weekend_price):
    return sum(weekend_price if night.weekday() in (4, 5) else price for night in nights(arrive, leave))
'''},
    {"path": "cart/totals.js", "bug": None, "code": '''
/** Prices are whole paise, so adding them never loses a fraction. */
export function totalPaise(items) {
  return items.reduce((sum, item) => sum + item.pricePaise * item.quantity, 0);
}

export function rupees(paise) {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(paise / 100);
}

export function cheapest(items) {
  return items.length ? items.reduce((a, b) => (b.pricePaise < a.pricePaise ? b : a)) : null;
}
'''},
    {"path": "mail/queue.js", "bug": None, "code": '''
import { sendMail } from './smtp.js'; // returns a promise that fails when the address is refused

export async function sendAll(messages) {
  const results = await Promise.allSettled(messages.map((m) => sendMail(m.to, m.text)));
  const failed = messages.filter((_, i) => results[i].status === 'rejected');
  return { sent: messages.length - failed.length, failed };
}
'''},
    {"path": "users/export.py", "bug": None, "code": '''
import csv
import io


def to_csv(users):
    """The users as CSV text. Cells that a spreadsheet would run as a formula are quoted."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["name", "email"])
    for user in users:
        writer.writerow([safe(user["name"]), safe(user["email"])])
    return out.getvalue()


def safe(text):
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text
'''},
]
