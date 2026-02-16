# ...existing imports and app/db initialization...


# ...existing imports and app/db initialization...

# Place these routes after app and db are defined

# Delete all schedule for a teacher
# (PASTE BELOW APP INITIALIZATION)

# Delete a timetable (batch)
# (PASTE BELOW APP INITIALIZATION)

from flask import Flask, render_template, redirect, url_for, request, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_mail import Mail
from werkzeug.security import generate_password_hash, check_password_hash
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import json
import random
from collections import defaultdict, OrderedDict

app = Flask(__name__)
app.secret_key = "your_secret_key_here"

# Database config
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///scheduler.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# Mail config (Gmail)
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'your_email@gmail.com'
app.config['MAIL_PASSWORD'] = 'your_app_password'
mail = Mail(app)

# Login manager
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Route to assign teacher schedule
@app.route('/assign_teacher_schedule', methods=['POST'])
@login_required
def assign_teacher_schedule():
    if current_user.role != 'admin':
        flash('Access denied', 'danger')
        return redirect(url_for('login'))
    teacher_name = request.form.get('teacher_name')
    # Remove old schedule for this teacher
    TeacherSchedule.query.filter_by(teacher_name=teacher_name).delete()
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    for day in days:
        for p in range(1, 6):
            time = request.form.get(f'time_{day}_{p}', '')
            subject = request.form.get(f'subject_{day}_{p}', '')
            class_or_batch = request.form.get(f'class_{day}_{p}', '')
            if subject or class_or_batch or time:
                entry = TeacherSchedule(
                    teacher_name=teacher_name,
                    day=day,
                    period=p,
                    time=time,
                    subject=subject,
                    class_or_batch=class_or_batch
                )
                db.session.add(entry)
    db.session.commit()
    flash('Teacher schedule updated!', 'success')
    return redirect(url_for('dashboard'))

# ----------------------
# Database Models
# ----------------------

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='student')
    email = db.Column(db.String(120), unique=True, nullable=True)


class Timetable(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    option_index = db.Column(db.Integer)
    data = db.Column(db.Text)  # Store JSON string
    status = db.Column(db.String(20), default='Pending')

# TeacherSchedule model for teacher schedules

class Memo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(20))  # assignments, exams, backlog
    title = db.Column(db.String(200))
    date = db.Column(db.String(20))
    description = db.Column(db.Text)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ----------------------
# Authentication
# ----------------------

@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            if user.role == 'admin':
                return redirect(url_for('dashboard'))
            elif user.role == 'teacher':
                return redirect(url_for('teacher_dashboard'))
            else:
                return redirect(url_for('student_dashboard'))
        else:
            flash('Invalid credentials', 'danger')
    return render_template('login.html')

class TeacherSchedule(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    teacher_name = db.Column(db.String(80), nullable=False)
    day = db.Column(db.String(20), nullable=False)
    period = db.Column(db.Integer, nullable=False)
    time = db.Column(db.String(20), nullable=True)
    subject = db.Column(db.String(100), nullable=True)
    class_or_batch = db.Column(db.String(100), nullable=True)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# ----------------------
# Admin Dashboard
# ----------------------

@app.route('/dashboard', methods=['GET', 'POST'])
@login_required
def dashboard():
    if current_user.role != 'admin':
        flash('Access denied', 'danger')
        return redirect(url_for('login'))

    timetables = []
    for tt in Timetable.query.all():
        for batch in json.loads(tt.data):
            timetables.append(batch)

    if request.method == 'POST':
        batch_name = request.form.get('batch_name')
        subjects = [s.strip() for s in request.form.get('subjects').split(',')]
        classes_per_week = [int(x) for x in request.form.get('classes_per_week').split(',')]
        max_classes_per_day = int(request.form.get('max_classes_per_day'))
        period_timings = [t.strip() for t in request.form.get('period_timings').split(',')]

        days_per_week = 6
        day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

        timetable = []
        subject_count = {subj: 0 for subj in subjects}

        for day in range(days_per_week):
            day_classes = []
            available_subjects = [subj for subj in subjects if subject_count[subj] < classes_per_week[subjects.index(subj)] and subj not in day_classes]
            slots_left = max_classes_per_day - len(day_classes)
            chosen = random.sample(available_subjects, min(len(available_subjects), slots_left))
            day_classes.extend(chosen)
            for subj in chosen:
                subject_count[subj] += 1
            class_slots = []
            for i, subj in enumerate(day_classes):
                time = period_timings[i] if i < len(period_timings) else ''
                class_slots.append({'subject': subj, 'time': time})
            timetable.append({'day': day_names[day], 'classes': class_slots})

        batch_data = [{'batch': batch_name, 'schedule': timetable}]
        tt = Timetable(user_id=current_user.id, option_index=0, data=json.dumps(batch_data), status='Approved')
        db.session.add(tt)
        db.session.commit()
        flash('Timetable added!', 'success')

    # Teacher schedules for display
    teacher_schedules = []
    for teacher in db.session.query(TeacherSchedule.teacher_name).distinct():
        entries = TeacherSchedule.query.filter_by(teacher_name=teacher.teacher_name).order_by(TeacherSchedule.day, TeacherSchedule.period).all()
        teacher_schedules.append({
            'name': teacher.teacher_name,
            'schedule': entries
        })
    teacher_users = User.query.filter_by(role='teacher').all()
    return render_template('admin_dashboard.html', timetables=timetables, teacher_schedules=teacher_schedules, teacher_users=teacher_users)
# Route to create a new teacher account
@app.route('/create_teacher', methods=['POST'])
@login_required
def create_teacher():
    if current_user.role != 'admin':
        flash('Access denied', 'danger')
        return redirect(url_for('login'))
    username = request.form.get('username')
    password = request.form.get('password')
    if not username or not password:
        flash('Username and password required.', 'danger')
        return redirect(url_for('dashboard'))
    if User.query.filter_by(username=username).first():
        flash('Username already exists.', 'danger')
        return redirect(url_for('dashboard'))
    new_teacher = User(username=username, password=generate_password_hash(password), role='teacher')
    db.session.add(new_teacher)
    db.session.commit()
    flash('Teacher account created!', 'success')
    return redirect(url_for('dashboard'))


# ----------------------
# Teacher Dashboard (NEW)
# ----------------------
# Utility: Transform teacher_schedule to a day-wise, period-wise table for display
def get_teacher_schedule_table(teacher_schedule):
    # Days in order
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    periods = [1, 2, 3, 4, 5]
    # Build table: {day: {period: entry}}
    table = OrderedDict()
    for day in days:
        table[day] = {p: None for p in periods}
    for entry in teacher_schedule:
        if entry['day'] in table and entry['period'] in table[entry['day']]:
            table[entry['day']][entry['period']] = entry
    return table

@app.route('/teacher_dashboard', methods=['GET'])
@login_required
def teacher_dashboard():
    if current_user.role != 'teacher':
        flash('Access denied', 'danger')
        return redirect(url_for('login'))
    teacher_name = current_user.username
    schedule_entries = TeacherSchedule.query.filter_by(teacher_name=teacher_name).order_by(TeacherSchedule.day, TeacherSchedule.period).all()
    teacher_schedule = [
        {
            'day': entry.day,
            'period': entry.period,
            'time': entry.time,
            'subject': entry.subject,
            'class_or_batch': entry.class_or_batch
        }
        for entry in schedule_entries
    ]
    schedule_table = get_teacher_schedule_table(teacher_schedule)
    return render_template('teacher_dashboard.html', schedule_table=schedule_table)

# ----------------------
# Student Dashboard
# ----------------------
@app.route('/student_dashboard', methods=['GET'])
@login_required
def student_dashboard():
    if current_user.role != 'student':
        flash('Access denied', 'danger')
        return redirect(url_for('login'))

    batches = []
    batch_names = []
    for tt in Timetable.query.all():
        for b in json.loads(tt.data):
            batches.append(b)
            batch_names.append(b['batch'])

    selected_batch = request.args.get('batch_name') or (batch_names[0] if batch_names else None)
    batch = next((b for b in batches if b['batch'] == selected_batch), None)
    return render_template('student_dashboard.html', batch=batch, batch_names=batch_names, selected_batch=selected_batch)

# ----------------------
# Memo Routes
# ----------------------
@app.route('/student_memo', methods=['GET', 'POST'])
@login_required
def student_memo():
    memo_type = request.args.get('memo_type', 'assignments')
    can_edit = current_user.role in ['student', 'admin']
    items = Memo.query.filter_by(type=memo_type).all()
    return render_template('student_memo.html', items=items, memo_type=memo_type, can_edit=can_edit)

@app.route('/add_memo', methods=['POST'])
@login_required
def add_memo():
    memo_type = request.form.get('memo_type')
    title = request.form.get('title')
    date = request.form.get('date')
    description = request.form.get('description')
    if current_user.role in ['student', 'admin']:
        new_memo = Memo(type=memo_type, title=title, date=date, description=description, user_id=current_user.id)
        db.session.add(new_memo)
        db.session.commit()
        # Teacher schedules for display
        teacher_schedules = []
        for teacher in db.session.query(TeacherSchedule.teacher_name).distinct():
            entries = TeacherSchedule.query.filter_by(teacher_name=teacher.teacher_name).order_by(TeacherSchedule.day, TeacherSchedule.period).all()
            teacher_schedules.append({
                'name': teacher.teacher_name,
                'schedule': entries
            })
    return redirect(url_for('student_memo', memo_type=memo_type))

@app.route('/delete_memo', methods=['POST'])
@login_required
def delete_memo():
    memo_id = int(request.form.get('item_id'))
    memo = Memo.query.get(memo_id)
    if memo and current_user.role in ['student', 'admin']:
        db.session.delete(memo)
        db.session.commit()
    return redirect(url_for('student_memo', memo_type=memo.type))

@app.route('/edit_memo', methods=['GET', 'POST'])
@login_required
def edit_memo():
    memo_id = int(request.args.get('item_id'))
    memo = Memo.query.get(memo_id)
    if request.method == 'POST':
        if current_user.role in ['student', 'admin']:
            memo.title = request.form['title']
            memo.date = request.form['date']
            memo.description = request.form['description']
            db.session.commit()
        return redirect(url_for('student_memo', memo_type=memo.type))
    return render_template('edit_memo.html', item=memo, memo_type=memo.type)

# ----------------------
# Profile
# ----------------------
@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    message = None
    if request.method == 'POST':
        new_username = request.form.get('username')
    # Route to assign teacher schedule
        new_password = request.form.get('password')
        if new_username:
            exists = User.query.filter(User.username==new_username, User.id!=current_user.id).first()
            if exists:
                message = 'Username already taken.'
            else:
                current_user.username = new_username
                db.session.commit()
                message = 'Username updated.'
        if new_password:
            current_user.password = generate_password_hash(new_password)
            db.session.commit()
            message = 'Password updated.'
    return render_template('profile.html', message=message, username=current_user.username)


@app.route('/download_pdf')
@login_required
def download_pdf():
    batch_name = request.args.get('batch_name')
    batch = None
    for tt in Timetable.query.all():
        for b in json.loads(tt.data):
            if b['batch'] == batch_name:
                batch = b
                break
    if not batch:
        return "No timetable found", 404

    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=letter)
    p.setFont("Helvetica-Bold", 16)
    p.drawString(50, 750, f"Timetable for {batch['batch']}")
    p.setFont("Helvetica", 12)
    y = 720
    for day in batch['schedule']:
        p.drawString(50, y, f"{day['day']}: {', '.join([cls['subject'] for cls in day['classes']])}")
        y -= 24
        if y < 50:
            p.showPage()
            y = 750
    p.save()
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name=f"{batch['batch']}_timetable.pdf", mimetype='application/pdf')


@app.route('/delete_teacher_schedule', methods=['POST'])
@login_required
def delete_teacher_schedule():
    if current_user.role != 'admin':
        flash('Access denied', 'danger')
        return redirect(url_for('login'))
    teacher_name = request.form.get('teacher_name')
    TeacherSchedule.query.filter_by(teacher_name=teacher_name).delete()
    db.session.commit()
    flash('Teacher schedule deleted!', 'success')
    return redirect(url_for('dashboard'))


@app.route('/delete_timetable', methods=['POST'])
@login_required
def delete_timetable():
    if current_user.role != 'admin':
        flash('Access denied', 'danger')
        return redirect(url_for('login'))
    batch_name = request.form.get('batch_name')
    for tt in Timetable.query.all():
        data = json.loads(tt.data)
        new_data = [b for b in data if b.get('batch') != batch_name]
        if len(new_data) < len(data):
            if new_data:
                tt.data = json.dumps(new_data)
                db.session.commit()
            else:
                db.session.delete(tt)
                db.session.commit()
    flash('Timetable deleted!', 'success')
    return redirect(url_for('dashboard'))


@app.route('/debug/teacher_schedules')
def debug_teacher_schedules():
    schedules = TeacherSchedule.query.order_by(TeacherSchedule.teacher_name, TeacherSchedule.day, TeacherSchedule.period).all()
    output = []
    for entry in schedules:
        output.append(f"{entry.teacher_name} | {entry.day} | Period {entry.period} | {entry.time} | {entry.subject} | {entry.class_or_batch}")
    return '<br>'.join(output) if output else 'No teacher schedules found.'


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Default users
        if not User.query.filter_by(username='admin').first():
            db.session.add(User(username='admin', password=generate_password_hash('admin123'), role='admin'))
        if not User.query.filter_by(username='teacher').first():
            db.session.add(User(username='teacher', password=generate_password_hash('teacher123'), role='teacher'))
        if not User.query.filter_by(username='student').first():
            db.session.add(User(username='student', password=generate_password_hash('student123'), role='student'))
        db.session.commit()
    app.run(host='0.0.0.0', port=5000, debug=True)
