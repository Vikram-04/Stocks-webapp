import os

from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import apology, login_required, lookup, usd

# Configure application
app = Flask(__name__)

# Custom filter
app.jinja_env.filters["usd"] = usd

# Configure session to use filesystem (instead of signed cookies)
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

# Configure CS50 Library to use SQLite database
db = SQL("sqlite:///finance.db")


@app.after_request
def after_request(response):
    """Ensure responses aren't cached"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


@app.route("/")
@login_required
def index():
    """Show portfolio of stocks"""
    user_stocks = db.execute(
        "SELECT stock_symbol, SUM(shares) AS shares FROM transactions WHERE user_id = ? GROUP BY stock_symbol", session["user_id"])
    cash = db.execute("SELECT cash FROM users WHERE id = ?", session["user_id"])
    cash = cash[0]["cash"]
    stocks = []
    total = 0
    for s in user_stocks:
        invested = 0
        shares = s["shares"]
        if shares > 0:
            stock = lookup(s["stock_symbol"])
            price = stock["price"]
            value = price*shares
            total += value
            shares_price = db.execute(
                "SELECT shares,price FROM transactions WHERE user_id = ? AND stock_symbol = ?", session["user_id"], s["stock_symbol"])
            for x in shares_price:
                invested += x["shares"]*x["price"]
            stock_return = usd(value - invested)
            stocks.append({"name": stock["name"], "shares": shares,
                          "price": usd(price), "value": usd(value), "return": stock_return})
    total += cash
    return render_template("index.html", stocks=stocks, cash=usd(cash), total=usd(total))


@app.route("/buy", methods=["GET", "POST"])
@login_required
def buy():
    """Buy shares of stock"""
    if request.method == "POST":
        symbol = request.form.get("symbol")
        company = lookup(symbol)
        if not symbol or not company:
            return apology("must provide valid stock symbol")
        shares = request.form.get("shares")
        try:
            shares = int(shares)
        except ValueError:
            return apology("must provide valid number of shares")
        if shares <= 0:
            return apology("must provide valid number of shares")
        user_id = session["user_id"]
        symbol = company["symbol"]
        price = company["price"]
        amount = shares*price
        cash = db.execute("SELECT cash FROM users WHERE id = ?", user_id)
        if amount > cash[0]["cash"]:
            return apology("Not enough cash")
        db.execute("INSERT OR IGNORE INTO stocks VALUES(?,?)", symbol, company["name"])
        db.execute("INSERT INTO transactions(user_id,stock_symbol,shares,price) VALUES(?,?,?,?)",
                   user_id, symbol, shares, price)
        db.execute("UPDATE users SET cash = cash-? WHERE id = ?", amount, user_id)
        return redirect("/")
    return render_template("buy.html")


@app.route("/history")
@login_required
def history():
    """Show history of transactions"""
    transactions = db.execute(
        "SELECT stock_symbol,shares,price,transaction_time FROM transactions WHERE user_id = ?", session["user_id"])
    trans_list = []
    for transaction in transactions:
        shares = transaction["shares"]
        if shares < 0:
            t_type = "sell"
        else:
            t_type = "buy"
        shares = abs(shares)
        price = transaction["price"]
        trans_list.append({"type": t_type, "symbol": transaction["stock_symbol"], "shares": shares, "price": usd(
            price), "time": transaction["transaction_time"]})
    return render_template("history.html", transactions=trans_list)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Log user in"""

    # Forget any user_id
    session.clear()

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        # Ensure username was submitted
        if not request.form.get("username"):
            return apology("must provide username", 403)

        # Ensure password was submitted
        elif not request.form.get("password"):
            return apology("must provide password", 403)

        # Query database for username
        rows = db.execute(
            "SELECT * FROM users WHERE username = ?", request.form.get("username")
        )

        # Ensure username exists and password is correct
        if len(rows) != 1 or not check_password_hash(
            rows[0]["hash"], request.form.get("password")
        ):
            return apology("invalid username and/or password", 403)

        # Remember which user has logged in
        session["user_id"] = rows[0]["id"]

        # Redirect user to home page
        return redirect("/")

    # User reached route via GET (as by clicking a link or via redirect)
    else:
        return render_template("login.html")


@app.route("/logout")
def logout():
    """Log user out"""

    # Forget any user_id
    session.clear()

    # Redirect user to login form
    return redirect("/")


@app.route("/quote", methods=["GET", "POST"])
@login_required
def quote():
    """Get stock quote."""
    if request.method == "POST":
        symbol = request.form.get("symbol")
        company = lookup(symbol)
        if not company:
            return apology("must enter valid stock name")
        price = usd(company["price"])
        return render_template("quoted.html", company=company, price=price)
    return render_template("quote.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register user"""
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        confirmation = request.form.get("confirmation")
        if not username:
            return apology("must provide username")
        if not password or not confirmation:
            return apology("must provide password and confirmation")
        if password != confirmation:
            return apology("password and confirmation must match")
        hash = generate_password_hash(password, method='scrypt', salt_length=1)
        try:
            db.execute("INSERT INTO users (username, hash) VALUES(?, ?)", username, hash)
        except ValueError:
            return apology("Username already exists")
        return redirect("/login")
    return render_template("register.html")


@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    """Sell shares of stock"""
    stocks = db.execute(
        "SELECT stock_symbol,SUM(shares) AS shares FROM transactions WHERE user_id = ? GROUP BY stock_symbol", session["user_id"])
    stocks_owned = []
    stock_list = []
    for stock in stocks:
        if stock["shares"] > 0:
            stocks_owned.append({"stock_symbol": stock["stock_symbol"], "shares": stock["shares"]})
            stock_list.append(stock["stock_symbol"])
    if request.method == "POST":
        symbol = request.form.get("symbol")
        if not symbol or symbol not in stock_list:
            return apology("must select a valid stock")
        shares = request.form.get("shares")
        try:
            shares = int(shares)
        except ValueError:
            return apology("must provide valid number of shares")
        shares_owned = [d["shares"] for d in stocks if d.get("stock_symbol") == symbol]
        if not shares or shares > shares_owned[0]:
            return apology("must enter valid number of shares")
        user_id = session["user_id"]
        stock = lookup(symbol)
        price = stock["price"]
        db.execute("INSERT INTO transactions(user_id,stock_symbol,shares,price) VALUES(?,?,?,?)",
                   user_id, symbol, -1*shares, price)
        db.execute("UPDATE users SET cash = cash+? WHERE id = ?", shares*price, user_id)
        return redirect("/")
    return render_template("sell.html", stocks=stocks_owned)
