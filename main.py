from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
import json, os, requests, sys, threading, webbrowser
from pathlib import Path

os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATA_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
app = Flask(__name__, static_folder=None)
CORS(app)

DB_FILE = DATA_DIR / "database.json"

def load_db():
    if not DB_FILE.exists():
        bundled_db = RESOURCE_DIR / "database.json"
        if bundled_db.exists() and bundled_db != DB_FILE:
            DB_FILE.write_bytes(bundled_db.read_bytes())
        else:
            return {"leaderboard": []}
    with open(DB_FILE, "r", encoding="utf-8") as f:
        try: return json.load(f)
        except: return {"leaderboard": []}

def save_db(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

@app.route("/")
def index(): return send_from_directory(RESOURCE_DIR / "frontend", "tablet.html")

@app.route("/tv")
def tv(): return send_from_directory(RESOURCE_DIR / "frontend", "tv_dashboard.html")

@app.route("/api/leaderboard")
def get_leaderboard():
    db = load_db()
    # Puanları sayıya çevirerek sırala (NaN koruması)
    return jsonify(sorted(db["leaderboard"], key=lambda x: float(x.get("water", 0)), reverse=True))

@app.route("/api/drive-files", methods=["POST"])
def get_files():
    token = request.json.get("access_token")
    try:
        service = build('drive', 'v3', credentials=Credentials(token=token))
        # Sadece çöpe atılmamış dosyaları listele
        results = service.files().list(fields="files(id, name, size)", q="trashed = false").execute()
        files = []
        for f in results.get('files', []):
            size = int(f.get('size', 0))
            if size == 0: continue
            water = (size / (1024**3)) * 0.01 # Tasarruf hesabı
            files.append({"id": f['id'], "name": f['name'], "size": f"{round(size/1024/1024, 2)}MB", "water": water})
        return jsonify(files)
    except Exception as e: return jsonify({"error": str(e)}), 500

@app.route("/api/delete-file", methods=["POST"])
def delete_file():
    data = request.json
    token = data.get("access_token")
    try:
        # Google'dan kimlik bilgilerini çek
        u_info = requests.get(f'https://www.googleapis.com/oauth2/v3/userinfo?access_token={token}').json()
        email = u_info.get("email")
        name = u_info.get("name", email.split('@')[0])

        # Dosyayı silmek yerine çöp kutusuna (trash) taşı
        service = build('drive', 'v3', credentials=Credentials(token=token))
        service.files().update(fileId=data.get("file_id"), body={'trashed': True}).execute()
        
        # Puanı işle
        db = load_db()
        user = next((u for u in db["leaderboard"] if u["email"] == email), None)
        if not user:
            user = {"email": email, "name": name, "water": 0.0}
            db["leaderboard"].append(user)
        
        user["water"] = round(float(user.get("water", 0)) + float(data.get("water", 0)), 6)
        save_db(db)
        return jsonify({"status": "success"})
    except Exception as e:
        print(f"HATA: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == "__main__":
    threading.Timer(1, webbrowser.open, args=("http://localhost:8001/",)).start()
    app.run(host="127.0.0.1", port=8001, debug=False, use_reloader=False)
