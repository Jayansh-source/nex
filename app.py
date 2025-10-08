from flask import Flask, request, jsonify, render_template, session
import requests, uuid, json, datetime, os

app = Flask(__name__, static_folder='.', template_folder='.')
app.secret_key = '1234'

BASE_URL = "https://nexgpt.a-lonely-ooo.workers.dev/?prompt="

# --- Login / Key Validation Setup ---
KEYS_FILE = 'keys.json'
def load_keys():
    if os.path.exists(KEYS_FILE):
        with open(KEYS_FILE,'r') as f:
            return json.load(f)
    return []

keys_list = load_keys()

LOGIN_LOG = 'login_log.json'
if not os.path.exists(LOGIN_LOG):
    with open(LOGIN_LOG,'w') as f: json.dump([], f)

def log_attempt(username, key, status, ip):
    entry = {
        'username': username,
        'key': key,
        'status': status,
        'ip': ip,
        'time': str(datetime.datetime.now())
    }
    with open(LOGIN_LOG,'r+') as f:
        logs = json.load(f)
        logs.append(entry)
        f.seek(0)
        json.dump(logs,f, indent=2)

@app.route('/login_page')
def login_page():
    return render_template('login.html')

@app.route('/validate_key', methods=['POST'])
def validate_key():
    data = request.get_json()
    username = data.get('username','').strip()
    key_input = data.get('key','').strip()
    user_ip = request.remote_addr

    if not username or not key_input:
        return jsonify({'valid':False,'message':'Username and key required'})

    for key_entry in keys_list:
        if key_entry['key'] == key_input:
            expiry_minutes = key_entry.get('expiry_minutes',0)
            now = datetime.datetime.now()
            session['key_time'] = str(now)
            session['expiry_minutes'] = expiry_minutes
            session['username'] = username
            session['key'] = key_input
            log_attempt(username,key_input,'valid',user_ip)
            return jsonify({'valid':True})

    log_attempt(username,key_input,'invalid',user_ip)
    return jsonify({'valid':False,'message':'Invalid key'})

@app.before_request
def require_key():
    allowed_paths = ['/login_page','/validate_key','/static/']
    if any([request.path.startswith(p) for p in allowed_paths]):
        return
    key = session.get('key')
    username = session.get('username')
    key_time = session.get('key_time')
    expiry_minutes = session.get('expiry_minutes',0)
    if not key or not username:
        return render_template('login.html')
    if key_time and expiry_minutes:
        key_time_dt = datetime.datetime.fromisoformat(key_time)
        if datetime.datetime.now() - key_time_dt > datetime.timedelta(minutes=expiry_minutes):
            session.clear()
            return render_template('login.html')

# --- Existing AI backend logic (unchanged) ---
temp_memory = {}

@app.route('/')
def index():
    return render_template('chat.html')

@app.route('/send', methods=['POST'])
def send():
    data = request.get_json()
    user_msg = data.get('message', '').strip()
    chat_id = data.get('chat_id', str(uuid.uuid4()))

    messages = temp_memory.get(chat_id, [])
    messages.append(f"User: {user_msg}")

    full_prompt = "\n".join(messages) + "\nAI:"
    full_url = BASE_URL + requests.utils.quote(full_prompt)

    try:
        response = requests.get(full_url, timeout=30)
        if response.status_code == 200:
            data_resp = response.json()
            reply = data_resp.get("response", "No response received").strip()

            result = {'reply': reply, 'chat_id': chat_id}

            messages.append(f"AI: {reply}")
            temp_memory[chat_id] = messages

            return jsonify(result)
        else:
            print(f"Error: HTTP {response.status_code} - {response.text}")
            return jsonify({'reply': "Server busy, try again later."}), 500
    except Exception as e:
        print(f"Error: {str(e)}")
        return jsonify({'reply': "Server busy or check connection."}), 500

@app.route('/clear_memory/<chat_id>', methods=['POST'])
def clear_memory(chat_id):
    if chat_id in temp_memory:
        temp_memory[chat_id] = []
    return jsonify({'status': 'success', 'message': f'Memory cleared for chat {chat_id}.'})

@app.route('/delete_chat/<chat_id>', methods=['POST'])
def delete_chat(chat_id):
    if chat_id in temp_memory:
        del temp_memory[chat_id]
    return jsonify({'status': 'success', 'message': f'Chat {chat_id} deleted.'})

@app.route('/rename_chat/<chat_id>', methods=['POST'])
def rename_chat(chat_id):
    data = request.get_json()
    new_name = data.get('new_name', '').strip()
    if chat_id in temp_memory and new_name:
        temp_memory[chat_id + "_name"] = new_name
    return jsonify({'status': 'success', 'message': f'Chat renamed to {new_name}.'})

@app.route('/get_memory_stats/<chat_id>')
def get_memory_stats(chat_id):
    messages = temp_memory.get(chat_id, [])
    stats = {
        'message_count': len(messages),
        'total_chars': sum(len(m) for m in messages),
        'created_at': ''
    }
    return jsonify(stats)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
