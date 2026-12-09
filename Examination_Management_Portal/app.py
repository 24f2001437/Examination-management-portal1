from flask import Flask, render_template, request, redirect, url_for, flash, session, make_response
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import datetime
from io import BytesIO
import csv

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-secret-key"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///emp.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)


# -------------------- DATABASE TABLES --------------------

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    approved = db.Column(db.Boolean, default=True)
    phone = db.Column(db.String(20))


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    code = db.Column(db.String(20), unique=True, nullable=False)
    description = db.Column(db.String(250))


class Examination(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    description = db.Column(db.String(250))
    booking_open = db.Column(db.Boolean, default=False)
    slot_creation_open = db.Column(db.Boolean, default=False)
    booking_deadline = db.Column(db.String(30))
    course = db.relationship("Course", backref="examinations")


class ExamSlot(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    examination_id = db.Column(db.Integer, db.ForeignKey("examination.id"), nullable=False)
    examiner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    slot_date = db.Column(db.String(20), nullable=False)
    start_time = db.Column(db.String(20), nullable=False)
    end_time = db.Column(db.String(20), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    is_open = db.Column(db.Boolean, default=True)
    examination = db.relationship("Examination", backref="slots")
    examiner = db.relationship("User", foreign_keys=[examiner_id])


class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    slot_id = db.Column(db.Integer, db.ForeignKey("exam_slot.id"), nullable=False)
    status = db.Column(db.String(20), default="Booked")
    booked_at = db.Column(db.String(30), default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    student = db.relationship("User", foreign_keys=[student_id])
    slot = db.relationship("ExamSlot", backref="bookings")


class Evaluation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("booking.id"), nullable=False, unique=True)
    marks = db.Column(db.Float, nullable=False)
    total_marks = db.Column(db.Float, default=100)
    remarks = db.Column(db.String(500))
    published = db.Column(db.Boolean, default=False)
    evaluated_at = db.Column(db.String(30), default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    booking = db.relationship("Booking", backref=db.backref("evaluation", uselist=False))


# -------------------- COMMON HELPERS --------------------

def current_user():
    if "user_id" in session:
        return db.session.get(User, session["user_id"])
    return None

@app.context_processor
def add_user_to_templates():
    return {"logged_user": current_user()}

def login_required(role=None):
    def decorator(function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                flash("Please log in first.", "warning")
                return redirect(url_for("login"))
            if role and user.role != role:
                flash("You are not allowed to open that page.", "danger")
                return redirect(url_for("dashboard"))
            if user.role == "examiner" and not user.approved:
                session.clear()
                flash("Your examiner account is waiting for admin approval.", "warning")
                return redirect(url_for("login"))
            return function(*args, **kwargs)
        return wrapper
    return decorator

def slot_booking_count(slot):
    active_bookings = Booking.query.filter_by(slot_id=slot.id, status="Booked").all()
    return len(active_bookings)

def slot_available(slot):
    return slot.is_open and slot_booking_count(slot) < slot.capacity

def get_examiner_slots(examiner_id):
    return ExamSlot.query.filter_by(examiner_id=examiner_id).order_by(ExamSlot.slot_date).all()


# -------------------- AUTHENTICATION --------------------

@app.route("/")
def home():
    if current_user():
        return redirect(url_for("dashboard"))
    return render_template("home.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "")
        phone = request.form.get("phone", "").strip()

        if not name or not email or not password or role not in ["student", "examiner"]:
            flash("Please fill all required fields correctly.", "danger")
        elif len(password) < 6:
            flash("Password must contain at least 6 characters.", "danger")
        elif User.query.filter_by(email=email).first():
            flash("This email is already registered.", "danger")
        else:
            new_user = User(
                name=name, email=email,
                password=generate_password_hash(password),
                role=role, phone=phone,
                approved=(role == "student")
            )
            db.session.add(new_user)
            db.session.commit()
            if role == "examiner":
                flash("Registration submitted. Admin approval is required before login.", "success")
            else:
                flash("Registration successful. You can log in now.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            if user.role == "examiner" and not user.approved:
                flash("Your account is not approved by admin yet.", "warning")
                return redirect(url_for("login"))
            session["user_id"] = user.id
            session["role"] = user.role
            flash("Welcome, " + user.name + "!", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required()
def dashboard():
    user = current_user()
    if user.role == "admin":
        return redirect(url_for("admin_dashboard"))
    if user.role == "examiner":
        return redirect(url_for("examiner_dashboard"))
    return redirect(url_for("student_dashboard"))


# -------------------- ADMIN --------------------

@app.route("/admin")
@login_required("admin")
def admin_dashboard():
    stats = {
        "courses": Course.query.count(),
        "examinations": Examination.query.count(),
        "examiners": User.query.filter_by(role="examiner", approved=True).count(),
        "students": User.query.filter_by(role="student").count(),
        "slots": ExamSlot.query.count(),
        "bookings": Booking.query.count()
    }
    exams = Examination.query.order_by(Examination.id.desc()).all()
    recent_bookings = Booking.query.order_by(Booking.id.desc()).limit(6).all()
    return render_template("admin_dashboard.html", stats=stats, exams=exams, recent_bookings=recent_bookings)

@app.route("/admin/courses", methods=["GET", "POST"])
@login_required("admin")
def courses():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        code = request.form.get("code", "").strip().upper()
        description = request.form.get("description", "").strip()
        if not name or not code:
            flash("Course name and code are required.", "danger")
        elif Course.query.filter_by(code=code).first():
            flash("Course code already exists.", "danger")
        else:
            db.session.add(Course(name=name, code=code, description=description))
            db.session.commit()
            flash("Course added successfully.", "success")
        return redirect(url_for("courses"))
    return render_template("courses.html", courses=Course.query.order_by(Course.name).all())

@app.route("/admin/course/delete/<int:course_id>", methods=["POST"])
@login_required("admin")
def delete_course(course_id):
    course = db.session.get(Course, course_id)
    if course:
        if Examination.query.filter_by(course_id=course.id).first():
            flash("This course has examinations. Remove those examinations first.", "warning")
        else:
            db.session.delete(course)
            db.session.commit()
            flash("Course deleted.", "success")
    return redirect(url_for("courses"))

@app.route("/admin/examinations", methods=["GET", "POST"])
@login_required("admin")
def examinations():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        course_id = request.form.get("course_id", type=int)
        description = request.form.get("description", "").strip()
        deadline = request.form.get("booking_deadline", "")
        if not title or not course_id or not db.session.get(Course, course_id):
            flash("Please enter a title and select a valid course.", "danger")
        else:
            exam = Examination(title=title, course_id=course_id, description=description,
                               booking_deadline=deadline)
            db.session.add(exam)
            db.session.commit()
            flash("Examination created.", "success")
        return redirect(url_for("examinations"))
    return render_template("examinations.html", examinations=Examination.query.order_by(Examination.id.desc()).all(),
                           courses=Course.query.all())

@app.route("/admin/examination/<int:exam_id>/settings", methods=["POST"])
@login_required("admin")
def examination_settings(exam_id):
    exam = db.session.get(Examination, exam_id)
    if exam:
        exam.slot_creation_open = request.form.get("slot_creation_open") == "yes"
        exam.booking_open = request.form.get("booking_open") == "yes"
        db.session.commit()
        flash("Examination settings updated.", "success")
    return redirect(url_for("examinations"))

@app.route("/admin/examination/<int:exam_id>/delete", methods=["POST"])
@login_required("admin")
def delete_examination(exam_id):
    exam = db.session.get(Examination, exam_id)
    if exam:
        slots = ExamSlot.query.filter_by(examination_id=exam.id).all()
        if slots:
            flash("This examination already has slots. Keep it for booking history.", "warning")
        else:
            db.session.delete(exam)
            db.session.commit()
            flash("Examination deleted.", "success")
    return redirect(url_for("examinations"))

@app.route("/admin/examiners")
@login_required("admin")
def examiners():
    pending = User.query.filter_by(role="examiner", approved=False).all()
    approved = User.query.filter_by(role="examiner", approved=True).all()
    return render_template("examiners.html", pending=pending, approved=approved)

@app.route("/admin/examiner/<int:user_id>/<action>", methods=["POST"])
@login_required("admin")
def examiner_action(user_id, action):
    examiner = db.session.get(User, user_id)
    if examiner and examiner.role == "examiner":
        if action == "approve":
            examiner.approved = True
            db.session.commit()
            flash("Examiner approved.", "success")
        elif action == "reject":
            db.session.delete(examiner)
            db.session.commit()
            flash("Examiner request rejected.", "info")
    return redirect(url_for("examiners"))

@app.route("/admin/slots")
@login_required("admin")
def admin_slots():
    return render_template("admin_slots.html", slots=ExamSlot.query.order_by(ExamSlot.slot_date).all(),
                           slot_booking_count=slot_booking_count)

@app.route("/admin/bookings")
@login_required("admin")
def admin_bookings():
    bookings = Booking.query.order_by(Booking.id.desc()).all()
    return render_template("admin_bookings.html", bookings=bookings)

@app.route("/admin/booking/<int:booking_id>/change", methods=["POST"])
@login_required("admin")
def change_booking(booking_id):
    booking = db.session.get(Booking, booking_id)
    new_slot_id = request.form.get("slot_id", type=int)
    new_slot = db.session.get(ExamSlot, new_slot_id) if new_slot_id else None
    if not booking or booking.status != "Booked" or not new_slot:
        flash("Booking or new slot was not found.", "danger")
    elif new_slot.examination_id != booking.slot.examination_id:
        flash("Please choose a slot for the same examination.", "danger")
    elif not slot_available(new_slot):
        flash("Selected slot is full or closed.", "warning")
    else:
        booking.slot_id = new_slot.id
        db.session.commit()
        flash("Booking rescheduled.", "success")
    return redirect(url_for("admin_bookings"))

@app.route("/admin/booking/<int:booking_id>/cancel", methods=["POST"])
@login_required("admin")
def admin_cancel_booking(booking_id):
    booking = db.session.get(Booking, booking_id)
    if booking:
        booking.status = "Cancelled"
        db.session.commit()
        flash("Booking cancelled.", "success")
    return redirect(url_for("admin_bookings"))


# -------------------- EXAMINER --------------------

@app.route("/examiner")
@login_required("examiner")
def examiner_dashboard():
    slots = get_examiner_slots(current_user().id)
    booking_ids = []
    for slot in slots:
        for booking in Booking.query.filter_by(slot_id=slot.id, status="Booked").all():
            booking_ids.append(booking.id)
    pending = 0
    for booking_id in booking_ids:
        booking = db.session.get(Booking, booking_id)
        if not booking.evaluation:
            pending += 1
    return render_template("examiner_dashboard.html", slots=slots, pending=pending,
                           slot_booking_count=slot_booking_count)

@app.route("/examiner/slots", methods=["GET", "POST"])
@login_required("examiner")
def examiner_slots():
    if request.method == "POST":
        exam_id = request.form.get("examination_id", type=int)
        exam = db.session.get(Examination, exam_id) if exam_id else None
        date = request.form.get("slot_date", "")
        start = request.form.get("start_time", "")
        end = request.form.get("end_time", "")
        capacity = request.form.get("capacity", type=int)
        if not exam or not exam.slot_creation_open:
            flash("Slot creation is closed for this examination.", "warning")
        elif not date or not start or not end or start >= end or not capacity or capacity < 1:
            flash("Please enter valid slot details.", "danger")
        else:
            slot = ExamSlot(examination_id=exam.id, examiner_id=current_user().id,
                            slot_date=date, start_time=start, end_time=end, capacity=capacity)
            db.session.add(slot)
            db.session.commit()
            flash("Slot created.", "success")
        return redirect(url_for("examiner_slots"))
    exams = Examination.query.filter_by(slot_creation_open=True).all()
    slots = get_examiner_slots(current_user().id)
    return render_template("examiner_slots.html", examinations=exams, slots=slots,
                           slot_booking_count=slot_booking_count)

@app.route("/examiner/slot/<int:slot_id>/update", methods=["POST"])
@login_required("examiner")
def update_slot(slot_id):
    slot = db.session.get(ExamSlot, slot_id)
    if not slot or slot.examiner_id != current_user().id:
        flash("Slot not found.", "danger")
    elif slot_booking_count(slot) > 0:
        flash("A slot cannot be edited after students have booked it.", "warning")
    else:
        slot.slot_date = request.form.get("slot_date", slot.slot_date)
        slot.start_time = request.form.get("start_time", slot.start_time)
        slot.end_time = request.form.get("end_time", slot.end_time)
        slot.capacity = request.form.get("capacity", type=int) or slot.capacity
        db.session.commit()
        flash("Slot updated.", "success")
    return redirect(url_for("examiner_slots"))

@app.route("/examiner/slot/<int:slot_id>/students")
@login_required("examiner")
def slot_students(slot_id):
    slot = db.session.get(ExamSlot, slot_id)
    if not slot or slot.examiner_id != current_user().id:
        flash("Slot not found.", "danger")
        return redirect(url_for("examiner_dashboard"))
    bookings = Booking.query.filter_by(slot_id=slot.id).all()
    return render_template("slot_students.html", slot=slot, bookings=bookings)

@app.route("/examiner/evaluate/<int:booking_id>", methods=["GET", "POST"])
@login_required("examiner")
def evaluate(booking_id):
    booking = db.session.get(Booking, booking_id)
    if not booking or booking.slot.examiner_id != current_user().id or booking.status != "Booked":
        flash("You can evaluate only students booked in your own slot.", "danger")
        return redirect(url_for("examiner_dashboard"))
    evaluation = Evaluation.query.filter_by(booking_id=booking.id).first()
    if request.method == "POST":
        marks = request.form.get("marks", type=float)
        total = request.form.get("total_marks", type=float)
        remarks = request.form.get("remarks", "").strip()
        if marks is None or total is None or total <= 0 or marks < 0 or marks > total:
            flash("Enter valid marks. Marks cannot be greater than total marks.", "danger")
        else:
            if not evaluation:
                evaluation = Evaluation(booking_id=booking.id, marks=marks, total_marks=total, remarks=remarks)
                db.session.add(evaluation)
            else:
                evaluation.marks = marks
                evaluation.total_marks = total
                evaluation.remarks = remarks
            db.session.commit()
            flash("Evaluation saved. Admin/student can see it after publication.", "success")
            return redirect(url_for("slot_students", slot_id=booking.slot_id))
    return render_template("evaluate.html", booking=booking, evaluation=evaluation)


# -------------------- STUDENT --------------------

@app.route("/student")
@login_required("student")
def student_dashboard():
    exams = Examination.query.filter_by(booking_open=True).all()
    bookings = Booking.query.filter_by(student_id=current_user().id).order_by(Booking.id.desc()).all()
    available_slots = []
    for exam in exams:
        for slot in ExamSlot.query.filter_by(examination_id=exam.id, is_open=True).all():
            if slot_available(slot):
                available_slots.append(slot)
    return render_template("student_dashboard.html", examinations=exams, bookings=bookings,
                           slots=available_slots, slot_booking_count=slot_booking_count)

@app.route("/student/book/<int:slot_id>", methods=["POST"])
@login_required("student")
def book_slot(slot_id):
    slot = db.session.get(ExamSlot, slot_id)
    if not slot or not slot.examination.booking_open or not slot_available(slot):
        flash("This slot is not available for booking.", "warning")
    elif Booking.query.filter_by(student_id=current_user().id, slot_id=slot.id, status="Booked").first():
        flash("You have already booked this slot.", "warning")
    else:
        existing = Booking.query.filter_by(student_id=current_user().id, status="Booked").all()
        already_booked = False
        for item in existing:
            if item.slot.examination_id == slot.examination_id:
                already_booked = True
        if already_booked:
            flash("You already have a booking for this examination.", "warning")
        else:
            booking = Booking(student_id=current_user().id, slot_id=slot.id)
            db.session.add(booking)
            db.session.commit()
            if slot_booking_count(slot) >= slot.capacity:
                slot.is_open = False
                db.session.commit()
            flash("Your examination slot has been booked.", "success")
    return redirect(url_for("student_dashboard"))

@app.route("/student/booking/<int:booking_id>/cancel", methods=["POST"])
@login_required("student")
def cancel_booking(booking_id):
    booking = db.session.get(Booking, booking_id)
    if not booking or booking.student_id != current_user().id:
        flash("Booking not found.", "danger")
    elif booking.slot.examination.booking_deadline and datetime.now().strftime("%Y-%m-%d") > booking.slot.examination.booking_deadline:
        flash("Booking cancellation deadline has passed.", "warning")
    else:
        booking.status = "Cancelled"
        booking.slot.is_open = True
        db.session.commit()
        flash("Booking cancelled.", "success")
    return redirect(url_for("student_dashboard"))

@app.route("/student/history")
@login_required("student")
def student_history():
    bookings = Booking.query.filter_by(student_id=current_user().id).order_by(Booking.id.desc()).all()
    return render_template("student_history.html", bookings=bookings)

@app.route("/student/results")
@login_required("student")
def student_results():
    bookings = Booking.query.filter_by(student_id=current_user().id, status="Booked").all()
    results = []
    for booking in bookings:
        if booking.evaluation and booking.evaluation.published:
            results.append(booking)
    return render_template("student_results.html", bookings=results)


# -------------------- PROFILE AND ADMIN REPORT --------------------

@app.route("/profile", methods=["GET", "POST"])
@login_required()
def profile():
    user = current_user()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        if name:
            user.name = name
            user.phone = phone
            db.session.commit()
            flash("Profile updated.", "success")
        else:
            flash("Name cannot be empty.", "danger")
        return redirect(url_for("profile"))
    return render_template("profile.html", user=user)

@app.route("/admin/results")
@login_required("admin")
def admin_results():
    evaluations = Evaluation.query.order_by(Evaluation.id.desc()).all()
    return render_template("admin_results.html", evaluations=evaluations)

@app.route("/admin/result/<int:evaluation_id>/publish", methods=["POST"])
@login_required("admin")
def publish_result(evaluation_id):
    evaluation = db.session.get(Evaluation, evaluation_id)
    if evaluation:
        evaluation.published = True
        db.session.commit()
        flash("Result published.", "success")
    return redirect(url_for("admin_results"))

@app.route("/scorecard/<int:booking_id>")
@login_required()
def scorecard(booking_id):
    booking = db.session.get(Booking, booking_id)
    user = current_user()
    if not booking or not booking.evaluation or not booking.evaluation.published:
        flash("Scorecard is not available yet.", "warning")
        return redirect(url_for("dashboard"))
    if user.role == "student" and booking.student_id != user.id:
        flash("You cannot view another student's scorecard.", "danger")
        return redirect(url_for("dashboard"))
    if user.role == "examiner" and booking.slot.examiner_id != user.id:
        flash("You cannot view another examiner's scorecard.", "danger")
        return redirect(url_for("dashboard"))
    return render_template("scorecard.html", booking=booking)

@app.route("/admin/export-bookings")
@login_required("admin")
def export_bookings():
    output = BytesIO()
    # CSV is generated in memory with a text wrapper.
    import io
    text_output = io.StringIO()
    writer = csv.writer(text_output)
    writer.writerow(["Booking ID", "Student", "Email", "Examination", "Course", "Examiner", "Date", "Time", "Status"])
    for booking in Booking.query.order_by(Booking.id).all():
        writer.writerow([booking.id, booking.student.name, booking.student.email,
                         booking.slot.examination.title, booking.slot.examination.course.name,
                         booking.slot.examiner.name, booking.slot.slot_date,
                         booking.slot.start_time, booking.status])
    response = make_response(text_output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=booking_history.csv"
    response.headers["Content-Type"] = "text/csv"
    return response


# -------------------- DATABASE INITIALIZATION --------------------

def initialize_database():
    with app.app_context():
        db.create_all()
        admin = User.query.filter_by(email="admin@emp.com").first()
        if not admin:
            admin = User(name="Portal Admin", email="admin@emp.com",
                         password=generate_password_hash("admin123"),
                         role="admin", approved=True)
            db.session.add(admin)
            db.session.commit()

if __name__ == "__main__":
    initialize_database()
    app.run(debug=True)
