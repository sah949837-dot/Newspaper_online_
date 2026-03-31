// Global variables
let currentPage = 1;
let currentCategory = 'all';
let currentSort = 'latest';
let isLoading = false;

// Load news feed
async function loadNews() {
    if (isLoading) return;
    isLoading = true;
    
    const params = new URLSearchParams({
        page: currentPage,
        sort: currentSort
    });
    
    if (currentCategory !== 'all') {
        params.append('category', currentCategory);
    }
    
    try {
        const response = await fetch(`/api/news?${params}`);
        const data = await response.json();
        
        if (currentPage === 1) {
            document.getElementById('newsFeed').innerHTML = '';
        }
        
        if (data.news.length === 0 && currentPage === 1) {
            document.getElementById('newsFeed').innerHTML = `
                <div class="col-12 text-center">
                    <div class="alert alert-info">No news articles found. Be the first to submit news!</div>
                </div>
            `;
            return;
        }
        
        data.news.forEach(news => renderNewsCard(news));
        
        // Show/hide load more button
        const loadMoreContainer = document.getElementById('loadMoreContainer');
        if (data.page < data.total_pages) {
            loadMoreContainer.style.display = 'block';
        } else {
            loadMoreContainer.style.display = 'none';
        }
        
        currentPage++;
    } catch (error) {
        console.error('Error loading news:', error);
        showToast('Error loading news. Please try again.', 'error');
    } finally {
        isLoading = false;
    }
}

// Render a single news card
function renderNewsCard(news) {
    const newsFeed = document.getElementById('newsFeed');
    const card = document.createElement('div');
    card.className = 'col-12';
    card.innerHTML = `
        <div class="news-card" data-news-id="${news.id}">
            <div class="news-card-header">
                <span class="news-category">${news.category || 'General'}</span>
                <h2 class="news-title">
                    <a href="#" onclick="viewNews(${news.id}); return false;">${escapeHtml(news.title)}</a>
                </h2>
                <div class="news-meta">
                    <span><i class="fas fa-user"></i> ${escapeHtml(news.author_name || 'Anonymous')}</span>
                    <span><i class="far fa-clock"></i> ${formatDate(news.published_at)}</span>
                    <span><i class="fas fa-eye"></i> ${news.views || 0} views</span>
                </div>
            </div>
            <div class="news-content">
                <p>${escapeHtml(news.content.substring(0, 200))}${news.content.length > 200 ? '...' : ''}</p>
            </div>
            <div class="engagement-bar">
                <button class="engagement-btn like-btn" onclick="toggleLike(${news.id}, this)" data-liked="${news.user_liked || false}">
                    <i class="${news.user_liked ? 'fas' : 'far'} fa-heart"></i>
                    <span class="likes-count">${news.likes || 0}</span>
                </button>
                <button class="engagement-btn" onclick="shareNews(${news.id})">
                    <i class="fas fa-share-alt"></i> Share
                </button>
                <button class="engagement-btn" onclick="toggleComments(${news.id})">
                    <i class="far fa-comment"></i> Comment
                </button>
                <button class="engagement-btn" onclick="aiSummarize(${news.id})">
                    <i class="fas fa-robot"></i> AI Summary
                </button>
            </div>
            <div class="comments-section" id="comments-${news.id}" style="display: none;">
                <div class="comment-form">
                    <textarea class="form-control mb-2" id="comment-${news.id}" rows="2" placeholder="Add a comment..."></textarea>
                    <button class="btn btn-sm btn-primary" onclick="addComment(${news.id})">Post Comment</button>
                </div>
                <div class="comments-list mt-3" id="comments-list-${news.id}"></div>
            </div>
        </div>
    `;
    newsFeed.appendChild(card);
}

// Toggle like
async function toggleLike(newsId, button) {
    if (!isLoggedIn()) {
        showToast('Please login to like news', 'warning');
        return;
    }
    
    try {
        const response = await fetch(`/api/news/${newsId}/like`, { method: 'POST' });
        const data = await response.json();
        
        const heartIcon = button.querySelector('i');
        const likesSpan = button.querySelector('.likes-count');
        
        if (data.liked) {
            heartIcon.className = 'fas fa-heart';
            likesSpan.textContent = parseInt(likesSpan.textContent) + 1;
            button.classList.add('liked');
        } else {
            heartIcon.className = 'far fa-heart';
            likesSpan.textContent = parseInt(likesSpan.textContent) - 1;
            button.classList.remove('liked');
        }
    } catch (error) {
        console.error('Error toggling like:', error);
    }
}

// Add comment
async function addComment(newsId) {
    if (!isLoggedIn()) {
        showToast('Please login to comment', 'warning');
        return;
    }
    
    const commentText = document.getElementById(`comment-${newsId}`).value;
    if (!commentText.trim()) {
        showToast('Please enter a comment', 'warning');
        return;
    }
    
    try {
        const response = await fetch(`/api/news/${newsId}/comments`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ content: commentText })
        });
        
        if (response.ok) {
            document.getElementById(`comment-${newsId}`).value = '';
            loadComments(newsId);
            showToast('Comment added!', 'success');
        }
    } catch (error) {
        console.error('Error adding comment:', error);
    }
}

// Load comments
async function loadComments(newsId) {
    try {
        const response = await fetch(`/api/news/${newsId}/comments`);
        const comments = await response.json();
        
        const commentsList = document.getElementById(`comments-list-${newsId}`);
        if (!commentsList) return;
        
        if (comments.length === 0) {
            commentsList.innerHTML = '<p class="text-muted">No comments yet. Be the first to comment!</p>';
            return;
        }
        
        commentsList.innerHTML = comments.map(comment => `
            <div class="comment">
                <div class="comment-header">
                    <strong class="comment-username">${escapeHtml(comment.username)}</strong>
                    <span class="comment-time">${formatDate(comment.created_at)}</span>
                </div>
                <div class="comment-content">${escapeHtml(comment.content)}</div>
                ${comment.replies && comment.replies.length > 0 ? `
                    <div class="replies mt-2 ml-4">
                        ${comment.replies.map(reply => `
                            <div class="comment">
                                <div class="comment-header">
                                    <strong class="comment-username">${escapeHtml(reply.username)}</strong>
                                    <span class="comment-time">${formatDate(reply.created_at)}</span>
                                </div>
                                <div class="comment-content">${escapeHtml(reply.content)}</div>
                            </div>
                        `).join('')}
                    </div>
                ` : ''}
            </div>
        `).join('');
    } catch (error) {
        console.error('Error loading comments:', error);
    }
}

// Submit news
document.getElementById('submitNewsForm')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    
    if (!isLoggedIn()) {
        showToast('Please login to submit news', 'warning');
        return;
    }
    
    const newsData = {
        title: document.getElementById('newsTitle').value,
        content: document.getElementById('newsContent').value,
        category: document.getElementById('newsCategory').value,
        location: document.getElementById('newsLocation').value,
        offered_price: parseFloat(document.getElementById('newsPrice').value)
    };
    
    try {
        const response = await fetch('/api/submissions', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(newsData)
        });
        
        if (response.ok) {
            showToast('News submitted successfully! Publishers will review it.', 'success');
            bootstrap.Modal.getInstance(document.getElementById('submitNewsModal')).hide();
            document.getElementById('submitNewsForm').reset();
        } else {
            const error = await response.json();
            showToast(error.error || 'Submission failed', 'error');
        }
    } catch (error) {
        console.error('Error submitting news:', error);
        showToast('Error submitting news. Please try again.', 'error');
    }
});

// AI Summarize
async function aiSummarize(newsId) {
    try {
        const response = await fetch(`/api/ai/summarize/${newsId}`);
        const data = await response.json();
        
        if (data.summary) {
            showToast(data.summary, 'info', 5000);
        }
    } catch (error) {
        console.error('Error getting summary:', error);
    }
}

// Load breaking news
async function loadBreakingNews() {
    try {
        const response = await fetch('/api/breaking-news');
        const breakingNews = await response.json();
        
        if (breakingNews.length > 0) {
            const ticker = document.getElementById('breakingNewsTicker');
            const content = document.getElementById('breakingContent');
            ticker.style.display = 'block';
            content.innerHTML = breakingNews.map(news => 
                `<span class="mx-3">🔴 ${escapeHtml(news.title)}</span>`
            ).join('');
        }
    } catch (error) {
        console.error('Error loading breaking news:', error);
    }
}

// Helper functions
function formatDate(dateString) {
    const date = new Date(dateString);
    const now = new Date();
    const diff = Math.floor((now - date) / 1000 / 60); // minutes
    
    if (diff < 1) return 'Just now';
    if (diff < 60) return `${diff} minutes ago`;
    if (diff < 1440) return `${Math.floor(diff / 60)} hours ago`;
    return date.toLocaleDateString();
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function showToast(message, type = 'info', duration = 3000) {
    // Simple toast implementation
    const toast = document.createElement('div');
    toast.className = `alert alert-${type === 'error' ? 'danger' : type} position-fixed bottom-0 end-0 m-3`;
    toast.style.zIndex = '9999';
    toast.innerHTML = message;
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), duration);
}

function isLoggedIn() {
    return !!localStorage.getItem('token');
}

function toggleComments(newsId) {
    const commentsDiv = document.getElementById(`comments-${newsId}`);
    if (commentsDiv.style.display === 'none') {
        commentsDiv.style.display = 'block';
        loadComments(newsId);
    } else {
        commentsDiv.style.display = 'none';
    }
}

function shareNews(newsId) {
    const url = `${window.location.origin}/news/${newsId}`;
    navigator.clipboard.writeText(url);
    showToast('Link copied to clipboard!', 'success');
}

function viewNews(newsId) {
    window.location.href = `/news.html?id=${newsId}`;
}

// Chatbot
let chatbotOpen = false;

function toggleChatbot() {
    const body = document.getElementById('chatbotBody');
    chatbotOpen = !chatbotOpen;
    body.style.display = chatbotOpen ? 'flex' : 'none';
}

async function sendMessage() {
    const input = document.getElementById('chatInput');
    const message = input.value.trim();
    
    if (!message) return;
    
    // Add user message
    const messagesDiv = document.getElementById('chatMessages');
    const userMsg = document.createElement('div');
    userMsg.className = 'message user';
    userMsg.textContent = message;
    messagesDiv.appendChild(userMsg);
    
    input.value = '';
    
    try {
        const response = await fetch('/api/ai/chatbot', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message })
        });
        
        const data = await response.json();
        
        const botMsg = document.createElement('div');
        botMsg.className = 'message bot';
        botMsg.textContent = data.reply || data.error || 'Sorry, I could not process that.';
        messagesDiv.appendChild(botMsg);
        
        messagesDiv.scrollTop = messagesDiv.scrollHeight;
    } catch (error) {
        console.error('Chatbot error:', error);
    }
}

// Event listeners for filters
document.querySelectorAll('#categoryFilter button').forEach(btn => {
    btn.addEventListener('click', () => {
        document.querySelectorAll('#categoryFilter button').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        currentCategory = btn.dataset.category;
        currentPage = 1;
        document.getElementById('newsFeed').innerHTML = '';
        loadNews();
    });
});

document.querySelectorAll('#sortFilter button').forEach(btn => {
    btn.addEventListener('click', () => {
        document.querySelectorAll('#sortFilter button').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        currentSort = btn.dataset.sort;
        currentPage = 1;
        document.getElementById('newsFeed').innerHTML = '';
        loadNews();
    });
});

document.getElementById('loadMoreBtn')?.addEventListener('click', loadNews);

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    loadNews();
    loadBreakingNews();
    
    // Auto-refresh breaking news every minute
    setInterval(loadBreakingNews, 60000);
});