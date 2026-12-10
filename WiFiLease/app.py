from flask import Flask, render_template, request, redirect, url_for, flash
from datetime import datetime
import math
import sqlite3

from database import (
    create_tables,
    add_package,
    get_packages,
    generate_voucher,
    get_vouchers,
    activate_voucher,
    get_sessions,
    update_expired_sessions,
    record_data_usage,
    get_dashboard_stats,
)

app = Flask(__name__)
app.secret_key = "change-this-development-secret-key"

# Create tables and apply any required database migrations.
create_tables()


@app.route("/")
def dashboard():
    update_expired_sessions()
    stats = get_dashboard_stats()
    recent_sessions = get_sessions()[:5]
    return render_template(
        "dashboard.html",
        stats=stats,
        recent_sessions=recent_sessions
    )


@app.route("/packages", methods=["GET", "POST"])
def packages():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        package_type = request.form.get("package_type", "").strip()
        price_input = request.form.get("price", "").strip()

        try:
            price = float(price_input)
            if not name:
                raise ValueError("Package name is required.")
            if not math.isfinite(price) or price <= 0:
                raise ValueError("Price must be a valid amount greater than zero.")

            duration_minutes = None
            data_limit_mb = None

            if package_type == "time":
                duration_minutes = int(request.form.get("duration_minutes", ""))
                if duration_minutes <= 0:
                    raise ValueError("Duration must be greater than zero.")
            elif package_type == "data":
                data_limit_mb = int(request.form.get("data_limit_mb", ""))
                if data_limit_mb <= 0:
                    raise ValueError("Data limit must be greater than zero.")
            else:
                raise ValueError("Please select a valid package type.")

            add_package(
                name,
                package_type,
                duration_minutes,
                data_limit_mb,
                price
            )
            flash("Package created successfully!", "success")

        except ValueError as error:
            flash(str(error), "error")

        return redirect(url_for("packages"))

    return render_template("packages.html", packages=get_packages())


@app.route("/vouchers", methods=["GET", "POST"])
def vouchers():
    if request.method == "POST":
        package_id = request.form.get("package_id", "").strip()

        try:
            if not package_id:
                raise ValueError("Please select a package.")

            code = generate_voucher(int(package_id))
            flash(f"Voucher generated successfully: {code}", "success")

        except ValueError as error:
            flash(str(error), "error")
        except (sqlite3.IntegrityError, sqlite3.Error):
            flash("The voucher could not be generated. Please check the selected package.", "error")

        return redirect(url_for("vouchers"))

    return render_template(
        "vouchers.html",
        packages=get_packages(),
        vouchers=get_vouchers()
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        code = request.form.get("code", "").strip()

        success, message = activate_voucher(
            full_name,
            username,
            email,
            phone,
            code
        )

        flash(message, "success" if success else "error")
        if success:
            return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/sessions")
def sessions():
    update_expired_sessions()
    all_sessions = get_sessions()
    updated_sessions = []

    for item in all_sessions:
        session = dict(item)

        if session["status"] == "expired":
            session["remaining"] = 0
        elif session["package_type"] == "data":
            limit_mb = session["data_limit_mb"] or 0
            used_mb = session["data_used_mb"] or 0
            session["remaining"] = max(0, limit_mb - used_mb)
        elif session["expires_at"]:
            expiry = datetime.fromisoformat(session["expires_at"])
            seconds_left = (expiry - datetime.now()).total_seconds()
            session["remaining"] = max(0, math.ceil(seconds_left / 60))
        else:
            session["remaining"] = None

        updated_sessions.append(session)

    return render_template("sessions.html", sessions=updated_sessions)


@app.route("/record-usage/<int:session_id>", methods=["POST"])
def record_usage(session_id):
    amount_input = request.form.get("amount_mb", "")

    try:
        amount_mb = float(amount_input)
        if not math.isfinite(amount_mb):
            raise ValueError

        success, message = record_data_usage(session_id, amount_mb)
        flash(message, "success" if success else "error")

    except ValueError:
        flash("Enter a valid data amount greater than zero.", "error")

    return redirect(url_for("sessions"))


if __name__ == "__main__":
    app.run(debug=True)
