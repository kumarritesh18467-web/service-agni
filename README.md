# AGGNI APPLIANCES — QR Product Complaint Portal

## Features
- Admin login and dashboard
- Add products and generate a unique QR code for each product
- Customer QR landing page with product details prefilled
- Customer complaint submission with optional photo upload
- Complaint ID generation
- Admin complaint search, status updates, technician assignment and remarks
- Customer complaint tracking using complaint ID + registered phone number
- SQLite database; no separate database server required

## Run locally (Windows)
1. Install Python 3.10 or newer.
2. Open this folder in VS Code.
3. Open Terminal and run:
   ```powershell
   py -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   python app.py
   ```
4. Open http://127.0.0.1:5000

## Default admin login
- Username: `admin`
- Password: `Admin@123`

Change the default password before deploying publicly. Set a strong `SECRET_KEY` environment variable. This starter app uses a simple local admin account; add password-change, rate limiting, HTTPS, backups and production WSGI hosting before public production use.

## Important QR deployment note
QR codes contain the website URL. For local testing they point to localhost and will only work on the same computer. Before printing QR codes for customers, deploy the app to a public HTTPS domain, create products again (or regenerate QR images after setting the final domain), and test scanning from a phone using mobile data.

## Storage
- `aggni.db`: SQLite database, created automatically on first run.
- `static/qr/`: generated QR code images.
- `static/uploads/`: customer-uploaded complaint photos.

Back up the database and uploads folder regularly. For deployment, use persistent storage; do not use an ephemeral server filesystem.
