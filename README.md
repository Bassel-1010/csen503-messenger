# csen503-messenger## Installation and Running (A)

1. Install Python 3.10 or newer.
2. Clone the repo: `git clone <repo-url>` then `cd <repo-folder>`.
3. Create a virtual environment: `python -m venv .venv`.
4. Activate it: `.venv\Scripts\activate` (Mac/Linux: `source .venv/bin/activate`).
5. Install dependencies: `pip install -r requirements.txt`.
6. Start the server: `uvicorn server.main:app --host 0.0.0.0 --port 8000`.
7. Find the laptop's IP: run `ipconfig` and read "IPv4 Address".
8. On each phone, connect to the same Wi-Fi and open `http://<laptop-ip>:8000`.
9. If the phone cannot connect, allow Python through Windows Firewall (Private networks).