import logging
from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from extentions import db
from models.operator import Operator
from models.passenger import Passenger
from models.user import User


auth_bp = Blueprint("auth", __name__, template_folder="../../templates", url_prefix="/auth")
logger = logging.getLogger(__name__)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()

        if not all((username, email, password, full_name, phone)):
            flash("All registration fields are required.", "danger")
        elif (
            User.query.filter((User.username == username) | (User.email == email)).first()
            or Passenger.query.filter_by(phone=phone).first()
        ):
            flash("That username, email, or phone number is already in use.", "danger")
        elif len(password) < 8:
            flash("Password must be at least 8 characters.", "danger")
        elif password != confirm_password:
            flash("The password confirmation does not match.", "danger")
        elif len(username) > 80 or len(email) > 120 or len(full_name) > 120 or len(phone) > 30:
            flash("One or more fields exceed the allowed length.", "danger")
        else:
            user = User(username=username, email=email, role="passenger")
            user.set_password(password)
            passenger = Passenger(full_name=full_name, phone=phone)
            user.passenger = passenger
            db.session.add(user)
            try:
                db.session.commit()
            except SQLAlchemyError:
                logger.exception("Could not register user %s", username)
                db.session.rollback()
                flash("Registration could not be completed. Check your details and try again.", "danger")
            else:
                login_user(user)
                flash("Registration completed successfully.", "success")
                return redirect(url_for("main.home"))

    return render_template("auth/register.html")


@auth_bp.route("/operator-register", methods=["GET", "POST"])
def operator_register():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))

    form = {
        "company_name": request.form.get("company_name", "").strip(),
        "registration_number": request.form.get("registration_number", "").strip(),
        "phone": request.form.get("phone", "").strip(),
        "username": request.form.get("username", "").strip(),
        "email": request.form.get("email", "").strip().lower(),
    }

    if request.method == "POST":
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        if not all(form.values()) or not password or not confirm_password:
            flash("All operator application fields are required.", "danger")
        elif (
            len(form["company_name"]) > 120
            or len(form["registration_number"]) > 80
            or len(form["phone"]) > 30
            or len(form["username"]) > 80
            or len(form["email"]) > 120
            or "@" not in form["email"]
        ):
            flash("One or more fields are invalid or exceed the allowed length.", "danger")
        elif len(password) < 12:
            flash("Password must be at least 12 characters.", "danger")
        elif password != confirm_password:
            flash("The password confirmation does not match.", "danger")
        elif User.query.filter(
            (func.lower(User.username) == form["username"].lower())
            | (func.lower(User.email) == form["email"])
        ).first():
            flash("That username or email address is already in use.", "danger")
        elif Operator.query.filter(
            func.lower(Operator.registration_number)
            == form["registration_number"].lower()
        ).first():
            flash("That company registration number is already in use.", "danger")
        else:
            user = User(
                username=form["username"],
                email=form["email"],
                role="operator",
                is_active=False,
            )
            user.set_password(password)
            user.operator = Operator(
                company_name=form["company_name"],
                registration_number=form["registration_number"].upper(),
                phone=form["phone"],
                approval_status="pending",
            )
            db.session.add(user)
            try:
                db.session.commit()
            except SQLAlchemyError:
                logger.exception("Could not submit operator application for %s", form["username"])
                db.session.rollback()
                flash("Your application could not be submitted. Please try again.", "danger")
            else:
                flash(
                    "Application submitted. You can log in after an administrator approves it.",
                    "success",
                )
                return redirect(url_for("auth.login"))

    return render_template("auth/operator_register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))

    if request.method == "POST":
        username_or_email = request.form.get("username_or_email", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter(
            (User.username == username_or_email)
            | (User.email == username_or_email.lower())
        ).first()

        if user is not None and user.check_password(password):
            if user.role == "operator" and user.operator is not None:
                if user.operator.approval_status != "approved":
                    flash(
                        "Your operator application is awaiting administrator approval."
                        if user.operator.approval_status == "pending"
                        else "This operator account has not been approved. Contact the administrator.",
                        "warning",
                    )
                    return render_template("auth/login.html")
            if not user.is_active:
                flash(
                    "Invalid username/email or password, or this account is inactive.",
                    "danger",
                )
                return render_template("auth/login.html")

            login_user(user)
            flash("Welcome back.", "success")
            next_page = request.args.get("next", "")
            role_home = {
                "admin": "admin.dashboard",
                "operator": "operator.dashboard",
            }.get(user.role, "main.home")
            parsed_next = urlsplit(next_page)
            if (
                parsed_next.scheme
                or parsed_next.netloc
                or not parsed_next.path.startswith("/")
                or parsed_next.path.startswith("//")
                or "\\" in parsed_next.path
            ):
                next_page = url_for(role_home)
            elif not next_page:
                next_page = url_for(role_home)
            return redirect(next_page)

        flash("Invalid username/email or password, or this account is inactive.", "danger")

    return render_template("auth/login.html")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.home"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    passenger = current_user.passenger

    if request.method == "POST" and passenger is not None:
        full_name = request.form.get("full_name", passenger.full_name).strip()
        phone = request.form.get("phone", passenger.phone).strip()
        phone_in_use = Passenger.query.filter(
            Passenger.phone == phone,
            Passenger.id != passenger.id,
        ).first()
        if not full_name or not phone:
            flash("Name and phone are required.", "danger")
        elif len(full_name) > 120 or len(phone) > 30:
            flash("One or more fields exceed the allowed length.", "danger")
        elif phone_in_use:
            flash("That phone number is already in use.", "danger")
        else:
            passenger.full_name = full_name
            passenger.phone = phone
            try:
                db.session.commit()
            except SQLAlchemyError:
                logger.exception("Could not update profile for user %s", current_user.id)
                db.session.rollback()
                flash("Profile could not be updated. Please try again.", "danger")
            else:
                flash("Profile updated.", "success")

    return render_template("auth/profile.html", passenger=passenger)
