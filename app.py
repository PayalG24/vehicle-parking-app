from flask import Flask, render_template, request, redirect, session, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from sqlalchemy import func
from models import db, User, ParkingLot, ParkingSpot, Reservation
import os
import math

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key")
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///parking.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

# Create tables & admin account
with app.app_context():
    db.create_all()
    admin = User.query.filter_by(email='admin@parking.com').first()

    if not admin:
        hashed_pw = generate_password_hash('Forgot password?')

        admin = User(
            full_name='admin',
            email='admin@parking.com',
            password=hashed_pw,
            role='admin'
        )

        db.session.add(admin)
        db.session.commit()

# -----------------------
# HOME PAGE
# -----------------------
@app.route('/')
def home():
    return render_template('common/index.html')

# -----------------------
# USER REGISTRATION
# -----------------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        full_name = request.form['full_name']
        email = request.form['email']
        password = request.form['password']

        if User.query.filter_by(email=email).first():
            return "Email already registered!"

        hashed_pw = generate_password_hash(password)
        user = User(full_name=full_name, email=email, password=hashed_pw, role='user')
        db.session.add(user)
        db.session.commit()
        return redirect('/login')

    return render_template('common/register.html')

# -----------------------
# LOGIN
# -----------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['role'] = user.role
            if user.role == 'admin':
                return redirect('/admin/dashboard')
            else:
                return redirect('/user/dashboard')
        return "Invalid credentials!"

    return render_template('common/login.html')

# -----------------------
# LOGOUT
# -----------------------
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

# -----------------------
# ADMIN DASHBOARD
# -----------------------
@app.route('/admin/dashboard')
def admin_dashboard():
    if session.get('role') != 'admin':
        return redirect('/login')

    lots = ParkingLot.query.all()
    return render_template('admin/dashboard.html', lots=lots)

# -----------------------
# ADMIN CREATE LOT
# -----------------------
@app.route('/admin/create_lot', methods=['POST'])
def create_lot():

    # Admin authentication
    if session.get('role') != 'admin':
        return redirect('/login')

    try:
        # Get form data safely
        name = request.form.get('name', '').strip()
        location = request.form.get('location', '').strip()

        # Validation
        if not name or not location:
            flash("Name and location are required")
            return redirect('/admin/dashboard')

        try:
            capacity = int(request.form.get('capacity', 0))
            price_per_hour = float(request.form.get('price_per_hour', 0))
        except ValueError:
            flash("Invalid numeric values")
            return redirect('/admin/dashboard')

        if capacity <= 0:
            flash("Capacity must be greater than 0")
            return redirect('/admin/dashboard')

        if price_per_hour < 0:
            flash("Price cannot be negative")
            return redirect('/admin/dashboard')

        # Optional duplicate check
        existing_lot = ParkingLot.query.filter_by(
            name=name,
            location=location
        ).first()

        if existing_lot:
            flash("Parking lot already exists")
            return redirect('/admin/dashboard')

        # Create parking lot
        lot = ParkingLot(
            name=name,
            location=location,
            capacity=capacity,
            price_per_hour=price_per_hour
        )

        db.session.add(lot)
        db.session.flush()  
        # flush gets lot.id before commit

        # Create parking spots
        spots = [
            ParkingSpot(lot_id=lot.id, status='A')
            for _ in range(capacity)
        ]

        db.session.add_all(spots)

        # Single commit
        db.session.commit()

        flash("Parking lot created successfully")

    except Exception as e:
        db.session.rollback()
        print(e)
        flash("Something went wrong while creating lot")

    return redirect('/admin/dashboard')

# -----------------------
# ADMIN EDIT LOT
# -----------------------
@app.route('/admin/edit_lot/<int:lot_id>', methods=['GET', 'POST'])
def edit_parking_lot(lot_id):
    if session.get('role') != 'admin':
        return redirect('/login')

    lot = ParkingLot.query.get_or_404(lot_id)

    if request.method == 'POST':
        lot.name = request.form['name']
        lot.location = request.form['location']
        lot.price_per_hour = float(request.form['price_per_hour'])
        db.session.commit()
        return redirect('/admin/dashboard')

    return render_template('admin/edit_lot.html', lot=lot)

# -----------------------
# ADMIN DELETE LOT
# -----------------------
@app.route('/admin/delete_lot/<int:lot_id>', methods=['POST'])
def delete_parking_lot(lot_id):
    if session.get('role') != 'admin':
        return redirect('/login')

    lot = ParkingLot.query.get_or_404(lot_id)
    db.session.delete(lot)
    db.session.commit()
    return redirect('/admin/dashboard')

# -----------------------
# ADMIN USER LOT
# -----------------------
@app.route('/admin/users')
def admin_users():

    if session.get('role') != 'admin':
        return redirect('/login')

    query = request.args.get('query')

    if query:

        users = User.query.filter(
            (User.full_name.ilike(f'%{query}%')) |
            (User.email.ilike(f'%{query}%')) |
            (User.role.ilike(f'%{query}%'))
        ).all()

    else:
        users = User.query.all()

    return render_template('admin/users.html', users=users)

@app.route('/admin/users/edit/<int:user_id>', methods=['GET', 'POST'])
def admin_edit_user(user_id):

    user = User.query.get_or_404(user_id)

    if request.method == 'POST':

        full_name = request.form.get('full_name')
        email = request.form.get('email')
        role = request.form.get('role')

        # Validation
        if not full_name or not email or not role:

            flash('All fields are required')

            return redirect(
                url_for(
                    'admin_edit_user',
                    user_id=user.id
                )
            )

        try:

            user.full_name = full_name
            user.email = email
            user.role = role

            db.session.commit()

            flash('User updated successfully')

            return redirect(url_for('admin_users'))

        except Exception as e:

            db.session.rollback()

            print(e)

            flash('Error updating user')

    return render_template('admin/edit_user.html', user=user)

@app.route('/admin/users/delete/<int:user_id>', methods=['POST'])
def delete_user(user_id):

    if session.get('role') != 'admin':
        return redirect('/login')

    try:
        user = User.query.get_or_404(user_id)

        # Delete user's reservations first
        reservations = Reservation.query.filter_by(user_id=user.id).all()

        for reservation in reservations:

            # Free the parking spot
            spot = ParkingSpot.query.get(reservation.spot_id)

            if spot:
                spot.status = 'A'

            db.session.delete(reservation)

        # Delete user
        db.session.delete(user)

        db.session.commit()

        flash('User deleted successfully')

    except Exception as e:

        db.session.rollback()

        print(e)

        flash('Error deleting user')

    return redirect(url_for('admin_users'))

# -----------------------
# ADMIN SEARCH
# -----------------------
@app.route('/admin/search', methods=['GET'])
def admin_search():
    if session.get('role') != 'admin':
        return redirect('/login')

    query = request.args.get('query', '').strip().lower()
    results = []

    if query:
        # Search in lot names and locations
        results = ParkingLot.query.filter(
            (ParkingLot.name.ilike(f"%{query}%")) |
            (ParkingLot.location.ilike(f"%{query}%"))
        ).all()

    return render_template('admin/search_results.html', query=query, results=results)

# -----------------------
# ADMIN STATS (SUMMARY)
# -----------------------
@app.route('/admin/stats')
def admin_stats():
    if session.get('role') != 'admin':
        return redirect('/login')

    # Total stats
    total_reservations = Reservation.query.count()
    total_revenue = db.session.query(func.sum(Reservation.cost)).scalar() or 0
    active_reservations = Reservation.query.filter(Reservation.end_time.is_(None)).count()

    # Daily reservations
    daily_q = db.session.query(
        func.date(Reservation.start_time), func.count()
    ).group_by(func.date(Reservation.start_time)).all()

    daily_data = {}
    for date, count in daily_q:
        if isinstance(date, str):
            date = datetime.strptime(date, "%Y-%m-%d")
        daily_data[date.strftime('%b %d')] = count

    # Reservations per lot
    lot_reservations = (
        db.session.query(
            ParkingLot.name,
            func.count(Reservation.id)
        )
        .select_from(ParkingLot)
        .join(ParkingSpot, ParkingSpot.lot_id == ParkingLot.id)
        .outerjoin(Reservation, Reservation.spot_id == ParkingSpot.id)
        .group_by(ParkingLot.name)
        .all()
    )

    lot_labels = [lot[0] for lot in lot_reservations]
    lot_counts = [lot[1] for lot in lot_reservations]

    return render_template(
        'admin/stats.html',
        stats={
            'total_reservations': total_reservations,
            'total_revenue': total_revenue,
            'active_reservations': active_reservations
        },
        lot_names=lot_labels,
        lot_counts=lot_counts,
        daily_labels=list(daily_data.keys()),
        daily_values=list(daily_data.values())
    )

# -----------------------
# USER DASHBOARD
# -----------------------
@app.route('/user/dashboard')
def user_dashboard():
    if session.get('role') != 'user':
        return redirect('/login')

    lots = ParkingLot.query.all()
    reservations = Reservation.query.filter_by(user_id=session['user_id']).all()
    return render_template('user/dashboard.html', lots=lots, reservations=reservations)

# -----------------------
# USER RESERVE
# -----------------------
@app.route('/user/reserve', methods=['POST'])
def reserve_spot():
    if session.get('role') != 'user':
        return redirect('/login')

    lot_id = request.form['lot_id']
    spot = ParkingSpot.query.filter_by(lot_id=lot_id, status='A').first()
    if not spot:
        return "No spots available!"

    spot.status = 'O'
    res = Reservation(user_id=session['user_id'], spot_id=spot.id)
    db.session.add(res)
    db.session.commit()
    return redirect('/user/dashboard')

# -----------------------
# USER RELEASE
# -----------------------
@app.route('/user/release', methods=['POST'])
def release_spot():
    if session.get('role') != 'user':
        return redirect('/login')

    res = Reservation.query.get(request.form['reservation_id'])
    if res and not res.end_time:
        res.end_time = datetime.now()
        duration_hours = (res.end_time - res.start_time).total_seconds() / 3600
        res.cost = round(duration_hours * res.spot.lot.price_per_hour, 2)
        res.spot.status = 'A'
        db.session.commit()
    return redirect('/user/dashboard')
# -----------------------
# RUN APP
# -----------------------
if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5050)