EXAMINATION MANAGEMENT PORTAL (EMP)
Beginner-friendly Flask project

1. Install Python 3.10 or newer.
2. Open terminal in this project folder.
3. Create a virtual environment (recommended):
   python -m venv venv
4. Activate it:
   Windows: venv\Scripts\activate
   Mac/Linux: source venv/bin/activate
5. Install packages:
   pip install -r requirements.txt
6. Run:
   python app.py
7. Open in browser:
   http://127.0.0.1:5000

ADMIN LOGIN
Email: admin@emp.com
Password: admin123

IMPORTANT
- SQLite database file emp.db is created automatically when app.py runs.
- Do not delete emp.db if you want to keep your data.
- Register an examiner, then approve that examiner using the Admin account.
- Add a course and examination as Admin.
- Open slot creation for that examination.
- Login as an approved Examiner and create a slot.
- Open student booking as Admin.
- Register/login as Student and book the slot.
- Examiner evaluates the booked student.
- Admin publishes the result.
- Student can then view and print the scorecard.

PROJECT NOTES
- All Python application code is inside app.py.
- HTML templates are inside templates/.
- CSS is inside static/.
- SQLite is used as required by the project statement.
- No SQL JOIN query is written in this project; data is accessed through simple model queries and relationships.
- This is a learning/V1 project. Before public deployment, set a secure SECRET_KEY, disable debug mode, add CSRF protection and review access controls.
- Email notifications and interactive statistics charts are not implemented in this starter version. Add them only if you understand and can demonstrate them.
