import os

from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import apology, login_required, lookup, usd, isINT
from decimal import Decimal
from datetime import datetime
from pytz import timezone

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

    # 1. Get user's liquid cash
    user_data = db.execute("SELECT cash FROM users WHERE id = ?", session["user_id"])
    cash = Decimal(str(user_data[0]["cash"]))

    # 2. Get all stocks owned by user
    stocks = db.execute("SELECT * FROM stocks WHERE user_id = ?", session["user_id"])

    # 3. Calculate total value of all stocks
    total_stock_value = Decimal(0)
    for stock in stocks:
        # Get CURRENT price from lookup (important!)
        quote = lookup(stock["symbol"])
        current_price = Decimal(str(quote["price"]))

        # Calculate current value of this holding
        holding_value = Decimal(str(stock["shares"])) * current_price
        total_stock_value += holding_value

        # Update the stock dict so the HTML template shows current data
        stock["cost"] = usd(current_price)
        stock["value"] = usd(holding_value)

    # 4. Grand Total = Cash + Total Stock Value
    grand_total = cash + total_stock_value

    return render_template("index.html", stocks=stocks, cash=cash, usd=usd, grand_total=grand_total)


@app.route("/buy", methods=["GET", "POST"])
@login_required
def buy():
    """Buy shares of stock"""

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        """Checking for Errors"""

        # Ensure symbol was submitted
        if not request.form.get("symbol"):
            return apology("must provide symbol", 400)

        # Ensure shares was submitted
        elif not request.form.get("shares"):
            return apology("must provide shares", 400)

        # Ensure symbol was validated
        if lookup(request.form.get("symbol")) == None:
            return apology("symbol inserted invalid", 400)

        # Ensure shares is INT
        shares = isINT(request.form.get("shares"))
        if shares == None:
            return apology("shares must be integer", 400)

        # Ensure shares 1 OR above
        if shares <= 0:
            return apology("invalid number of shares", 400)

        # Ensure users has enough cash to afford the stock
        cash = db.execute("SELECT cash FROM users where id = ?", session["user_id"])
        cashed_decimal = Decimal(str(cash[0]["cash"]))

        cost = lookup(request.form.get("symbol"))
        value = Decimal(request.form.get("shares")) * Decimal(str(cost["price"]))

        if cashed_decimal < value:
            return apology("insufficient funds", 400)


        """Accept, Proceed"""
        # Add stock to portfolio (stocks table)
        stocks = db.execute("SELECT * FROM stocks WHERE symbol = ? AND user_id = ?", request.form.get("symbol").upper(), session["user_id"])

        # First time with the stock
        if len(stocks) == 0:
            db.execute("INSERT INTO stocks (user_id, symbol, shares, cost, value) VALUES (?, ?, ?, ?, ?)", session["user_id"], request.form.get("symbol").upper(), str(shares), cost["price"], str(value))

        # Second or later time with the stock
        else:
            currentShares = int(stocks[0]["shares"]) + shares
            currentValue = Decimal(currentShares) * Decimal(str(cost["price"]))
            db.execute("UPDATE stocks SET shares = ?, cost = ?, value = ? WHERE symbol = ? AND user_id = ?", str(currentShares), cost["price"], str(currentValue), request.form.get("symbol").upper(), session["user_id"])

        # Update cash to reflect purchased stock
        balance = cashed_decimal - value
        db.execute("UPDATE users SET cash = ? WHERE id = ?", str(balance), session["user_id"])

        # History Recap
        flash(f"{shares} of {request.form.get("symbol").upper()}'s shares Bought!")
        db.execute("INSERT INTO histories (user_id, symbol, shares, price, transacted) VALUES (?, ?, ?, ?, ?)", session["user_id"], request.form.get("symbol").upper(), request.form.get("shares"), str(cost["price"]), str(datetime.now(timezone('Asia/Jakarta'))))

        # Redirect user to home page
        return redirect("/")


    # User reached route via GET (as by clicking a link or via redirect)
    else:
        return render_template("buy.html")


@app.route("/history")
@login_required
def history():
    """Show history of transactions"""

    histories = db.execute("SELECT * FROM histories WHERE user_id = ?", session["user_id"])
    return render_template("history.html", histories=histories, usd=usd)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Log user in"""

    # Forget any user_id
    session.clear()

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        # Ensure username was submitted
        if not request.form.get("username"):
            return apology("must provide username", 400)

        # Ensure password was submitted
        elif not request.form.get("password"):
            return apology("must provide password", 400)

        # Query database for username
        rows = db.execute(
            "SELECT * FROM users WHERE username = ?", request.form.get("username")
        )

        # Ensure username exists and password is correct
        if len(rows) != 1 or not check_password_hash(
            rows[0]["hash"], request.form.get("password")
        ):
            return apology("invalid username and/or password", 400)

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

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        """Checking for Errors"""

        symbol = request.form.get("symbol")

        # Ensure symbol was submitted
        if not symbol:
            return apology("must provide stock symbol", 400)

        # Ensure symbol was validated by Lookup function
        if lookup(symbol) == None:
            return apology("symbol inserted invalid", 400)

        # Use the Lookup function
        stock = lookup(symbol)

        # Convert stock price into usd format
        price = usd(stock["price"])

        # Display the final output
        return render_template("quoted.html", stock=stock, price=price)

    # User reached route via GET (as by clicking a link or via redirect)
    else:
        return render_template("quote.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    """Checking for Errors"""

    # Forget any user_id
    session.clear()

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        """ Checking for Errors """
        # Ensure username was submitted
        if not request.form.get("username"):
            return apology("must provide username", 400)

        # Ensure password was submitted
        elif not request.form.get("password"):
            return apology("must provide password", 400)

        # Ensure confirmation was submitted
        elif not request.form.get("confirmation"):
            return apology("must provide password confirmation", 400)

        # Ensure password and confirmation was matched
        if request.form.get("password") != request.form.get("confirmation"):
            return apology("passwords don't match", 400)

        # Ensure username wasn't already taken
        rowsA = db.execute("SELECT * FROM users WHERE username = ?", request.form.get("username"))

        if len(rowsA) == 1:
            return apology("username already taken", 400)


        """Accept, Proceed into Database"""

        # Ensure plaintext convert into hash password
        hashed_password = generate_password_hash(request.form.get("password"))

        # Add User into Database
        username = request.form.get("username")
        db.execute("INSERT INTO users (username, hash) VALUES (?, ?)", username, hashed_password)

        # Log User In
        rows = db.execute("SELECT * FROM users WHERE username = ?", username)

        if len(rows) != 1 or not check_password_hash(rows[0]["hash"], request.form.get("password")):
            return apology("invalid username and/or password", 400)

        session["user_id"] = rows[0]["id"]

        # Redirect user to home page
        return redirect("/")


    # User reached route via GET (as by clicking a link or via redirect)
    else:
        return render_template("register.html")


@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    """Sell shares of stock"""

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        """Checking for Errors"""

        # Ensure symbol was submitted
        if not request.form.get("symbol"):
            return apology("must provide symbol", 400)

        # Ensure shares was submitted
        elif not request.form.get("shares"):
            return apology("must provide shares", 400)

        # Ensure shares is INT
        shares = isINT(request.form.get("shares"))
        if shares == None:
            return apology("shares must be integer", 400)

        # Ensure shares 1 OR above
        if shares <= 0:
            return apology("invalid number of shares", 400)


        """Accept, Proceed"""

        # Ensure users has enough shares to sell the stock
        userShares0 = db.execute("SELECT shares FROM stocks WHERE user_id = ? AND symbol = ?", session["user_id"], request.form.get("symbol"))
        userShares = int(userShares0[0]["shares"])

        if userShares < shares:
            return apology("insufficient shares", 400)

        # Update THE Stock's shares after sold (stocks table)
        sharesBalance = userShares - shares
        cost = lookup(request.form.get("symbol"))

        if sharesBalance > 0:
            # If there's leftover, keep The Stock's Row
            value = Decimal(sharesBalance) * Decimal(str(cost["price"]))
            db.execute("UPDATE stocks SET shares = ?, value = ? WHERE user_id = ? AND symbol = ?", str(sharesBalance), str(value), session["user_id"], request.form.get("symbol").upper())

        else:
            # Remove The Stock's Row if shares == 0
            db.execute("DELETE FROM stocks WHERE user_id = ? AND symbol = ?", session["user_id"], request.form.get("symbol").upper())

        # Update cash to reflect sold stock (users table)
        currentCash0 = db.execute("SELECT cash FROM users where id = ?", session["user_id"])
        currentCash = Decimal(str(currentCash0[0]["cash"]))

        balance = currentCash + (Decimal(shares) * Decimal(str(cost["price"])))
        db.execute("UPDATE users SET cash = ? WHERE id = ?", str(balance), session["user_id"])

        # History Recap
        flash(f"{shares} of {request.form.get("symbol").upper()}'s shares Sold!")
        quantity = int(request.form.get("shares")) * -1
        db.execute("INSERT INTO histories (user_id, symbol, shares, price, transacted) VALUES (?, ?, ?, ?, ?)", session["user_id"], request.form.get("symbol").upper(), quantity, str(cost["price"]), str(datetime.now(timezone('Asia/Jakarta'))))

        # Redirect user to home page
        return redirect("/")

    # User reached route via GET (as by clicking a link or via redirect)
    else:
        stocks = db.execute("SELECT * FROM stocks WHERE user_id = ?", session["user_id"])
        return render_template("sell.html", stocks=stocks)
