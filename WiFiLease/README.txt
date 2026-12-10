WiFiLease - Professional Cisco-inspired interface

WHAT'S INCLUDED
- Flask application and SQLite database layer
- Dashboard, package management, voucher management, customer activation and sessions
- Responsive navigation sidebar and consistent layouts
- Inter-inspired typography with system-font fallbacks
- Cisco-inspired blue, navy, white and light-grey visual theme

RUN
1. Back up your existing wifilease.db before replacing project files.
2. Extract this ZIP.
3. Copy the contents of the WiFiLease_Professional folder into your existing project folder.
4. Keep your existing virtual environment and wifilease.db file.
5. Open PowerShell in the folder containing app.py.
6. Activate your virtual environment if it is not already active.
7. Install dependencies if needed: python -m pip install -r requirements.txt
8. Run: python app.py
9. Open http://127.0.0.1:5000

NOTES
- The interface uses the Inter font from Google Fonts when internet access is available.
  If unavailable, it falls back to Segoe UI or another system sans-serif font.
- Existing database logic and routes are retained; this package is a visual redesign.
- Make a backup of wifilease.db before replacing files.
- Data usage is simulated. This prototype does not control a real Wi-Fi router,
  enforce internet access, or measure actual network traffic.
- There is no payment processing, email delivery, or admin authentication.
- Change app.secret_key before any real deployment. Do not deploy Flask debug mode publicly.
