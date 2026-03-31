from flask import Flask, request, jsonify, session, send_from_directory
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps
import sqlite3
from datetime import datetime, timedelta
import os
import json
import stripe
from dotenv import load_dotenv
import requests
from openai import OpenAI

load_dotenv()

app = Flask(__name__, static_folder='../frontend', static_url_path='')
app.secret_key = os.getenv('SECRET_KEY', 'your-secret-key-change-in-production')
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Initialize extensions
CORS(app, supports_credentials=True)
stripe.api_key = os.getenv('STRIPE_SECRET_KEY')
client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs('static/uploads', exist_ok=True)

# Database setup
DATABASE = 'newspaper_platform.db'

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_database():
    """Initialize all database tables"""
    conn = get_db()
    c = conn.cursor()
    
    # Users table with roles
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            full_name TEXT,
            bio TEXT,
            avatar TEXT,
            role TEXT DEFAULT 'reader',
            balance REAL DEFAULT 0,
            total_earned REAL DEFAULT 0,
            reputation INTEGER DEFAULT 0,
            verified BOOLEAN DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # News submissions (citizen journalists)
    c.execute('''
        CREATE TABLE IF NOT EXISTS news_submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            category TEXT,
            location TEXT,
            media_urls TEXT,
            status TEXT DEFAULT 'pending',
            admin_feedback TEXT,
            offered_price REAL,
            final_price REAL,
            published_news_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')
    
    # Published news articles
    c.execute('''
        CREATE TABLE IF NOT EXISTS published_news (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submission_id INTEGER,
            author_id INTEGER,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            summary TEXT,
            category TEXT,
            image_url TEXT,
            views INTEGER DEFAULT 0,
            likes INTEGER DEFAULT 0,
            shares INTEGER DEFAULT 0,
            payment_amount REAL,
            payment_status TEXT DEFAULT 'pending',
            published_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (submission_id) REFERENCES news_submissions(id),
            FOREIGN KEY (author_id) REFERENCES users(id)
        )
    ''')
    
    # Social interactions
    c.execute('''
        CREATE TABLE IF NOT EXISTS interactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            news_id INTEGER,
            type TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, news_id, type),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (news_id) REFERENCES published_news(id)
        )
    ''')
    
    # Comments with replies
    c.execute('''
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            news_id INTEGER,
            parent_id INTEGER,
            content TEXT,
            likes INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (news_id) REFERENCES published_news(id),
            FOREIGN KEY (parent_id) REFERENCES comments(id)
        )
    ''')
    
    # Follow system
    c.execute('''
        CREATE TABLE IF NOT EXISTS follows (
            follower_id INTEGER,
            following_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (follower_id, following_id),
            FOREIGN KEY (follower_id) REFERENCES users(id),
            FOREIGN KEY (following_id) REFERENCES users(id)
        )
    ''')
    
    # Payment transactions
    c.execute('''
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            news_id INTEGER,
            amount REAL,
            stripe_payment_id TEXT,
            status TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (news_id) REFERENCES published_news(id)
        )
    ''')
    
    # Breaking news alerts
    c.execute('''
        CREATE TABLE IF NOT EXISTS breaking_news (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            news_id INTEGER,
            title TEXT,
            priority INTEGER DEFAULT 1,
            expires_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (news_id) REFERENCES published_news(id)
        )
    ''')
    
    # Create default admin account
    admin_exists = c.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
    if not admin_exists:
        hashed_pw = generate_password_hash('admin123')
        c.execute('''
            INSERT INTO users (username, email, password, full_name, role, verified)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', ('admin', 'admin@newspaper.com', hashed_pw, 'System Admin', 'admin', 1))
    
    # Create sample publisher account
    publisher_exists = c.execute("SELECT id FROM users WHERE username = 'publisher'").fetchone()
    if not publisher_exists:
        hashed_pw = generate_password_hash('publisher123')
        c.execute('''
            INSERT INTO users (username, email, password, full_name, role, verified)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', ('publisher', 'publisher@dailynews.com', hashed_pw, 'Daily News Publisher', 'publisher', 1))
    
    conn.commit()
    conn.close()

# Call initialization
init_database()

# ============ AUTHENTICATION DECORATORS ============
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Please login first'}), 401
        return f(*args, **kwargs)
    return decorated

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user_id' not in session:
                return jsonify({'error': 'Please login first'}), 401
            if session.get('role') not in roles:
                return jsonify({'error': 'Insufficient permissions'}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator

# ============ AUTHENTICATION ROUTES ============
@app.route('/')
def serve_frontend():
    return send_from_directory('../frontend', 'index.html')

@app.route('/<path:path>')
def serve_static(path):
    return send_from_directory('../frontend', path)

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')
    full_name = data.get('full_name')
    role = data.get('role', 'reader')
    
    if not all([username, email, password]):
        return jsonify({'error': 'Missing required fields'}), 400
    
    hashed_password = generate_password_hash(password)
    
    conn = get_db()
    try:
        conn.execute(
            'INSERT INTO users (username, email, password, full_name, role) VALUES (?, ?, ?, ?, ?)',
            (username, email, hashed_password, full_name, role)
        )
        conn.commit()
        return jsonify({'message': 'Registration successful! Please login.'}), 201
    except sqlite3.IntegrityError as e:
        return jsonify({'error': 'Username or email already exists'}), 409
    finally:
        conn.close()

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    username = data.get('username')
    password = data.get('password')
    
    conn = get_db()
    user = conn.execute(
        'SELECT id, username, password, role, verified FROM users WHERE username = ?',
        (username,)
    ).fetchone()
    conn.close()
    
    if user and check_password_hash(user['password'], password):
        session['user_id'] = user['id']
        session['username'] = user['username']
        session['role'] = user['role']
        return jsonify({
            'message': 'Login successful',
            'user': {
                'id': user['id'],
                'username': user['username'],
                'role': user['role'],
                'verified': user['verified']
            }
        })
    
    return jsonify({'error': 'Invalid credentials'}), 401

@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': 'Logged out'})

@app.route('/api/me')
def get_current_user():
    if 'user_id' not in session:
        return jsonify({'error': 'Not logged in'}), 401
    
    conn = get_db()
    user = conn.execute(
        '''SELECT id, username, email, full_name, bio, avatar, role, 
                  balance, total_earned, reputation, verified 
           FROM users WHERE id = ?''',
        (session['user_id'],)
    ).fetchone()
    conn.close()
    
    return jsonify(dict(user))

# ============ NEWS SUBMISSION (Citizen Journalism) ============
@app.route('/api/submissions', methods=['POST'])
@login_required
def submit_news():
    """Users submit news for potential publication"""
    data = request.json
    title = data.get('title')
    content = data.get('content')
    category = data.get('category')
    location = data.get('location')
    media_urls = data.get('media_urls', [])
    offered_price = data.get('offered_price', 0)
    
    if not all([title, content]):
        return jsonify({'error': 'Title and content required'}), 400
    
    conn = get_db()
    
    # Check if user has good reputation (optional bonus)
    user = conn.execute('SELECT reputation FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    
    cursor = conn.execute('''
        INSERT INTO news_submissions (user_id, title, content, category, location, media_urls, offered_price)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (session['user_id'], title, content, category, location, json.dumps(media_urls), offered_price))
    
    submission_id = cursor.lastrowid
    conn.commit()
    conn.close()
    
    # Send notification to publishers (in real app, would send email/SMS)
    print(f"New submission #{submission_id}: {title} from user {session['username']}")
    
    return jsonify({
        'message': 'News submitted successfully! Publishers will review it.',
        'submission_id': submission_id
    }), 201

@app.route('/api/submissions')
def get_submissions():
    """Get submissions (filtered by role)"""
    if 'user_id' not in session:
        return jsonify({'error': 'Login required'}), 401
    
    conn = get_db()
    
    if session.get('role') in ['admin', 'publisher']:
        # Publishers see all pending submissions
        submissions = conn.execute('''
            SELECT s.*, u.username, u.reputation, u.verified
            FROM news_submissions s
            JOIN users u ON s.user_id = u.id
            WHERE s.status = 'pending'
            ORDER BY s.created_at DESC
        ''').fetchall()
    else:
        # Regular users see their own submissions
        submissions = conn.execute('''
            SELECT s.*, 
                   CASE WHEN p.id IS NOT NULL THEN 1 ELSE 0 END as is_published
            FROM news_submissions s
            LEFT JOIN published_news p ON s.id = p.submission_id
            WHERE s.user_id = ?
            ORDER BY s.created_at DESC
        ''', (session['user_id'],)).fetchall()
    
    conn.close()
    return jsonify([dict(s) for s in submissions])

@app.route('/api/submissions/<int:id>/review', methods=['POST'])
@role_required('admin', 'publisher')
def review_submission(id):
    """Publisher reviews and decides on submission"""
    data = request.json
    action = data.get('action')  # 'approve' or 'reject'
    offered_price = data.get('offered_price')
    feedback = data.get('feedback')
    
    conn = get_db()
    submission = conn.execute('SELECT * FROM news_submissions WHERE id = ?', (id,)).fetchone()
    
    if not submission:
        return jsonify({'error': 'Submission not found'}), 404
    
    if action == 'approve':
        # Generate AI summary
        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "Create a 2-sentence summary of this news article."},
                    {"role": "user", "content": submission['content'][:1000]}
                ]
            )
            summary = response.choices[0].message.content
        except:
            summary = submission['content'][:200] + "..."
        
        # Create published news article
        cursor = conn.execute('''
            INSERT INTO published_news (submission_id, author_id, title, content, summary, category, payment_amount)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (id, submission['user_id'], submission['title'], submission['content'], 
              summary, submission['category'], offered_price))
        
        published_id = cursor.lastrowid
        
        # Update submission status
        conn.execute('''
            UPDATE news_submissions 
            SET status = 'approved', final_price = ?, admin_feedback = ?, reviewed_at = CURRENT_TIMESTAMP,
                published_news_id = ?
            WHERE id = ?
        ''', (offered_price, feedback, published_id, id))
        
        # Update user balance
        conn.execute('''
            UPDATE users 
            SET balance = balance + ?, total_earned = total_earned + ?,
                reputation = reputation + 10
            WHERE id = ?
        ''', (offered_price, offered_price, submission['user_id']))
        
        conn.commit()
        
        return jsonify({
            'message': f'News approved! User will be paid ${offered_price}',
            'published_id': published_id
        })
    
    elif action == 'reject':
        conn.execute('''
            UPDATE news_submissions 
            SET status = 'rejected', admin_feedback = ?, reviewed_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (feedback, id))
        conn.commit()
        
        return jsonify({'message': 'Submission rejected', 'feedback': feedback})
    
    conn.close()
    return jsonify({'error': 'Invalid action'}), 400

# ============ PUBLISHED NEWS (With Social Features) ============
@app.route('/api/news')
def get_news():
    """Get published news with filtering and pagination"""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    category = request.args.get('category')
    sort = request.args.get('sort', 'latest')  # latest, trending, most_liked
    
    offset = (page - 1) * per_page
    
    conn = get_db()
    
    query = '''
        SELECT n.*, u.username as author_name, u.verified as author_verified
        FROM published_news n
        JOIN users u ON n.author_id = u.id
        WHERE 1=1
    '''
    params = []
    
    if category:
        query += " AND n.category = ?"
        params.append(category)
    
    if sort == 'trending':
        query += " ORDER BY (n.likes * 2 + n.shares * 3 + n.views) DESC"
    elif sort == 'most_liked':
        query += " ORDER BY n.likes DESC"
    else:
        query += " ORDER BY n.published_at DESC"
    
    query += " LIMIT ? OFFSET ?"
    params.extend([per_page, offset])
    
    news = conn.execute(query, params).fetchall()
    
    # Get total count
    total = conn.execute('SELECT COUNT(*) FROM published_news').fetchone()[0]
    
    # Check user interactions if logged in
    if 'user_id' in session:
        for item in news:
            user_liked = conn.execute('''
                SELECT 1 FROM interactions 
                WHERE user_id = ? AND news_id = ? AND type = 'like'
            ''', (session['user_id'], item['id'])).fetchone()
            item['user_liked'] = bool(user_liked)
    
    conn.close()
    
    return jsonify({
        'news': [dict(n) for n in news],
        'total': total,
        'page': page,
        'per_page': per_page,
        'total_pages': (total + per_page - 1) // per_page
    })

@app.route('/api/news/<int:id>')
def get_news_detail(id):
    conn = get_db()
    
    # Increment views
    conn.execute('UPDATE published_news SET views = views + 1 WHERE id = ?', (id,))
    conn.commit()
    
    news = conn.execute('''
        SELECT n.*, u.username as author_name, u.verified as author_verified,
               u.bio as author_bio, u.avatar as author_avatar
        FROM published_news n
        JOIN users u ON n.author_id = u.id
        WHERE n.id = ?
    ''', (id,)).fetchone()
    
    if not news:
        return jsonify({'error': 'News not found'}), 404
    
    # Get interaction counts
    likes_count = conn.execute('SELECT COUNT(*) FROM interactions WHERE news_id = ? AND type = "like"', (id,)).fetchone()[0]
    shares_count = conn.execute('SELECT COUNT(*) FROM interactions WHERE news_id = ? AND type = "share"', (id,)).fetchone()[0]
    
    result = dict(news)
    result['likes_count'] = likes_count
    result['shares_count'] = shares_count
    
    # Check user interactions
    if 'user_id' in session:
        user_liked = conn.execute('''
            SELECT 1 FROM interactions WHERE user_id = ? AND news_id = ? AND type = 'like'
        ''', (session['user_id'], id)).fetchone()
        result['user_liked'] = bool(user_liked)
    
    conn.close()
    return jsonify(result)

@app.route('/api/news/<int:id>/like', methods=['POST'])
@login_required
def like_news(id):
    conn = get_db()
    
    # Check if already liked
    existing = conn.execute('''
        SELECT 1 FROM interactions WHERE user_id = ? AND news_id = ? AND type = 'like'
    ''', (session['user_id'], id)).fetchone()
    
    if existing:
        # Unlike
        conn.execute('DELETE FROM interactions WHERE user_id = ? AND news_id = ? AND type = "like"',
                    (session['user_id'], id))
        conn.execute('UPDATE published_news SET likes = likes - 1 WHERE id = ?', (id,))
        conn.commit()
        conn.close()
        return jsonify({'liked': False, 'likes_count': None})
    else:
        # Like
        conn.execute('INSERT INTO interactions (user_id, news_id, type) VALUES (?, ?, "like")',
                    (session['user_id'], id))
        conn.execute('UPDATE published_news SET likes = likes + 1 WHERE id = ?', (id,))
        conn.commit()
        
        # Get updated count
        count = conn.execute('SELECT likes FROM published_news WHERE id = ?', (id,)).fetchone()
        conn.close()
        return jsonify({'liked': True, 'likes_count': count['likes']})

@app.route('/api/news/<int:id>/share', methods=['POST'])
@login_required
def share_news(id):
    conn = get_db()
    conn.execute('INSERT INTO interactions (user_id, news_id, type) VALUES (?, ?, "share")',
                (session['user_id'], id))
    conn.execute('UPDATE published_news SET shares = shares + 1 WHERE id = ?', (id,))
    conn.commit()
    conn.close()
    return jsonify({'message': 'News shared!'})

# ============ COMMENTS SYSTEM ============
@app.route('/api/news/<int:id>/comments')
def get_comments(id):
    conn = get_db()
    comments = conn.execute('''
        SELECT c.*, u.username, u.avatar, u.verified
        FROM comments c
        JOIN users u ON c.user_id = u.id
        WHERE c.news_id = ? AND c.parent_id IS NULL
        ORDER BY c.likes DESC, c.created_at DESC
    ''', (id,)).fetchall()
    
    # Get replies for each comment
    result = []
    for comment in comments:
        comment_dict = dict(comment)
        replies = conn.execute('''
            SELECT c.*, u.username, u.avatar, u.verified
            FROM comments c
            JOIN users u ON c.user_id = u.id
            WHERE c.parent_id = ?
            ORDER BY c.created_at ASC
        ''', (comment['id'],)).fetchall()
        comment_dict['replies'] = [dict(r) for r in replies]
        result.append(comment_dict)
    
    conn.close()
    return jsonify(result)

@app.route('/api/news/<int:id>/comments', methods=['POST'])
@login_required
def add_comment(id):
    data = request.json
    content = data.get('content')
    parent_id = data.get('parent_id')
    
    if not content:
        return jsonify({'error': 'Comment cannot be empty'}), 400
    
    conn = get_db()
    cursor = conn.execute('''
        INSERT INTO comments (user_id, news_id, parent_id, content)
        VALUES (?, ?, ?, ?)
    ''', (session['user_id'], id, parent_id, content))
    
    comment_id = cursor.lastrowid
    conn.commit()
    
    # Get the created comment
    comment = conn.execute('''
        SELECT c.*, u.username, u.avatar, u.verified
        FROM comments c
        JOIN users u ON c.user_id = u.id
        WHERE c.id = ?
    ''', (comment_id,)).fetchone()
    
    conn.close()
    return jsonify(dict(comment)), 201

# ============ FOLLOW SYSTEM ============
@app.route('/api/users/<int:user_id>/follow', methods=['POST'])
@login_required
def follow_user(user_id):
    if user_id == session['user_id']:
        return jsonify({'error': 'Cannot follow yourself'}), 400
    
    conn = get_db()
    
    existing = conn.execute('''
        SELECT 1 FROM follows WHERE follower_id = ? AND following_id = ?
    ''', (session['user_id'], user_id)).fetchone()
    
    if existing:
        conn.execute('DELETE FROM follows WHERE follower_id = ? AND following_id = ?',
                    (session['user_id'], user_id))
        conn.commit()
        conn.close()
        return jsonify({'following': False})
    else:
        conn.execute('INSERT INTO follows (follower_id, following_id) VALUES (?, ?)',
                    (session['user_id'], user_id))
        conn.commit()
        conn.close()
        return jsonify({'following': True})

# ============ PAYMENT SYSTEM ============
@app.route('/api/create-payment-intent', methods=['POST'])
@login_required
def create_payment_intent():
    """Create Stripe payment intent for purchasing news credits"""
    data = request.json
    amount = data.get('amount')
    
    try:
        intent = stripe.PaymentIntent.create(
            amount=int(amount * 100),  # Convert to cents
            currency='usd',
            metadata={'user_id': session['user_id']}
        )
        return jsonify({'clientSecret': intent.client_secret})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/payment-success', methods=['POST'])
@login_required
def payment_success():
    """Handle successful payment"""
    data = request.json
    amount = data.get('amount')
    stripe_payment_id = data.get('payment_id')
    
    conn = get_db()
    conn.execute('''
        INSERT INTO payments (user_id, amount, stripe_payment_id, status)
        VALUES (?, ?, ?, 'completed')
    ''', (session['user_id'], amount, stripe_payment_id))
    
    conn.execute('UPDATE users SET balance = balance + ? WHERE id = ?',
                (amount, session['user_id']))
    conn.commit()
    conn.close()
    
    return jsonify({'message': 'Payment successful! Credits added to your balance.'})

@app.route('/api/withdraw', methods=['POST'])
@login_required
def withdraw_earnings():
    """Journalists withdraw their earnings"""
    data = request.json
    amount = data.get('amount')
    
    conn = get_db()
    user = conn.execute('SELECT balance FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    
    if user['balance'] < amount:
        return jsonify({'error': 'Insufficient balance'}), 400
    
    conn.execute('UPDATE users SET balance = balance - ? WHERE id = ?', (amount, session['user_id']))
    conn.commit()
    conn.close()
    
    # In production, integrate with Stripe Connect to actually send money
    return jsonify({'message': f'Withdrawal of ${amount} initiated! Will be sent to your bank account.'})

# ============ AI FEATURES ============
@app.route('/api/ai/summarize/<int:news_id>')
def ai_summarize(news_id):
    """AI-powered news summarization"""
    conn = get_db()
    news = conn.execute('SELECT title, content FROM published_news WHERE id = ?', (news_id,)).fetchone()
    conn.close()
    
    if not news:
        return jsonify({'error': 'News not found'}), 404
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a news summarizer. Provide a concise, informative summary in 2-3 sentences."},
                {"role": "user", "content": f"Summarize: {news['title']}\n\n{news['content'][:1000]}"}
            ]
        )
        return jsonify({'summary': response.choices[0].message.content})
    except Exception as e:
        return jsonify({'error': 'AI service unavailable'}), 500

@app.route('/api/ai/chatbot', methods=['POST'])
def ai_chatbot():
    """News assistant chatbot"""
    data = request.json
    message = data.get('message')
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a helpful news assistant. Help users find news articles, understand topics, and navigate the platform."},
                {"role": "user", "content": message}
            ]
        )
        return jsonify({'reply': response.choices[0].message.content})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ============ DASHBOARD STATS ============
@app.route('/api/dashboard/stats')
@login_required
def dashboard_stats():
    """Get personalized dashboard statistics"""
    conn = get_db()
    role = session.get('role')
    
    stats = {}
    
    if role == 'reader':
        # Reader stats
        stats['liked_news'] = conn.execute('''
            SELECT COUNT(*) FROM interactions 
            WHERE user_id = ? AND type = 'like'
        ''', (session['user_id'],)).fetchone()[0]
        
        stats['comments'] = conn.execute('''
            SELECT COUNT(*) FROM comments WHERE user_id = ?
        ''', (session['user_id'],)).fetchone()[0]
        
        stats['following'] = conn.execute('''
            SELECT COUNT(*) FROM follows WHERE follower_id = ?
        ''', (session['user_id'],)).fetchone()[0]
    
    elif role in ['admin', 'publisher']:
        # Publisher stats
        stats['pending_submissions'] = conn.execute('''
            SELECT COUNT(*) FROM news_submissions WHERE status = 'pending'
        ''').fetchone()[0]
        
        stats['total_articles'] = conn.execute('SELECT COUNT(*) FROM published_news').fetchone()[0]
        stats['total_users'] = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
        stats['total_earnings_paid'] = conn.execute('SELECT SUM(payment_amount) FROM published_news').fetchone()[0] or 0
    
    else:  # journalist/contributor
        stats['submissions'] = conn.execute('''
            SELECT COUNT(*) FROM news_submissions WHERE user_id = ?
        ''', (session['user_id'],)).fetchone()[0]
        
        stats['approved'] = conn.execute('''
            SELECT COUNT(*) FROM news_submissions 
            WHERE user_id = ? AND status = 'approved'
        ''', (session['user_id'],)).fetchone()[0]
        
        stats['earnings'] = conn.execute('''
            SELECT COALESCE(SUM(payment_amount), 0) FROM published_news 
            WHERE author_id = ?
        ''', (session['user_id'],)).fetchone()[0]
        
        stats['balance'] = conn.execute('SELECT balance FROM users WHERE id = ?', 
                                       (session['user_id'],)).fetchone()[0]
    
    conn.close()
    return jsonify(stats)

# ============ BREAKING NEWS ALERTS ============
@app.route('/api/breaking-news')
def get_breaking_news():
    conn = get_db()
    breaking = conn.execute('''
        SELECT b.*, n.title, n.id as news_id
        FROM breaking_news b
        JOIN published_news n ON b.news_id = n.id
        WHERE b.expires_at > CURRENT_TIMESTAMP
        ORDER BY b.priority DESC, b.created_at DESC
        LIMIT 5
    ''').fetchall()
    conn.close()
    return jsonify([dict(b) for b in breaking])

@app.route('/api/breaking-news', methods=['POST'])
@role_required('admin', 'publisher')
def create_breaking_news():
    data = request.json
    news_id = data.get('news_id')
    priority = data.get('priority', 1)
    expires_hours = data.get('expires_hours', 24)
    
    conn = get_db()
    conn.execute('''
        INSERT INTO breaking_news (news_id, title, priority, expires_at)
        SELECT ?, title, ?, datetime('now', '+' || ? || ' hours')
        FROM published_news WHERE id = ?
    ''', (news_id, priority, expires_hours, news_id))
    conn.commit()
    conn.close()
    
    return jsonify({'message': 'Breaking news alert created!'})

if __name__ == '__main__':
    app.run(debug=True, port=5000, host='0.0.0.0')