import click
import os
from flask import Flask
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from extentions import csrf, db, login_manager, migrate


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object("config.Config")

    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    app.config.setdefault(
        "BUS_UPLOAD_FOLDER",
        os.path.join(app.instance_path, "bus-images"),
    )

    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "warning"

    @app.context_processor
    def inject_template_globals():
        from datetime import datetime, timezone

        return {"current_year": datetime.now(timezone.utc).year}

    from models import (
        Booking,
        Bus,
        Operator,
        Passenger,
        Payment,
        Route,
        Seat,
        SeatAvailability,
        Ticket,
        Trip,
        User,
    )

    @app.cli.command("init-db")
    def init_db_command():
        db.create_all()
        print("Database initialized.")

    @app.cli.command("seed-demo")
    def seed_demo_command():
        from demo_models import seed_demo_data

        print(seed_demo_data(app))

    @app.cli.command("add-demo-trips")
    def add_demo_trips_command():
        """Add reusable sample buses and departures without resetting the database."""
        from demo_models import add_demo_trips

        try:
            click.echo(add_demo_trips(app))
        except RuntimeError as error:
            db.session.rollback()
            raise click.ClickException(str(error)) from error

    @app.cli.command("create-admin")
    @click.option("--username", prompt=True, help="Login username for the platform administrator.")
    @click.option("--email", prompt=True, help="Email address for the platform administrator.")
    def create_admin_command(username, email):
        """Create the first platform administrator using a securely prompted password."""
        from models import User

        username = username.strip()
        email = email.strip().lower()
        if not username or len(username) > 80:
            raise click.ClickException("Username must contain 1 to 80 characters.")
        if not email or len(email) > 120 or "@" not in email:
            raise click.ClickException("Enter a valid email address (maximum 120 characters).")
        if User.query.filter_by(role="admin").first():
            raise click.ClickException(
                "A platform administrator already exists. This bootstrap command only creates the first admin."
            )
        if User.query.filter(
            (func.lower(User.username) == username.lower())
            | (func.lower(User.email) == email)
        ).first():
            raise click.ClickException("That username or email address is already in use.")

        password = click.prompt(
            "Admin password (minimum 12 characters)",
            hide_input=True,
            confirmation_prompt=True,
        )
        if len(password) < 12:
            raise click.ClickException("Admin passwords must be at least 12 characters.")

        admin = User(username=username, email=email, role="admin")
        admin.set_password(password)
        db.session.add(admin)
        try:
            db.session.commit()
        except SQLAlchemyError as error:
            db.session.rollback()
            raise click.ClickException("Could not create the administrator account.") from error
        click.echo(f"Platform administrator {username!r} created.")

    from blueprints.auth.routes import auth_bp
    from blueprints.main.routes import main_bp
    from blueprints.booking.routes import booking_bp
    from blueprints.api.routes import api_bp
    from blueprints.payments.routes import mpesa_bp
    from blueprints.operators.routes import operator_bp
    from blueprints.admin.routes import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(booking_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(mpesa_bp)
    app.register_blueprint(operator_bp)
    app.register_blueprint(admin_bp)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])
