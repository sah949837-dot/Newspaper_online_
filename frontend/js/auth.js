// Handle login
document.getElementById('loginForm')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    
    const username = document.getElementById('loginUsername').value;
    const password = document.getElementById('loginPassword').value;
    
    try {
        const response = await fetch('/api/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password })
        });
        
        if (response.ok) {
            const data = await response.json();
            localStorage.setItem('token', data.token);
            localStorage.setItem('user', JSON.stringify(data.user));
            updateUIForLoggedInUser(data.user);
            bootstrap.Modal.getInstance(document.getElementById('loginModal')).hide();
            showToast('Login successful!', 'success');
            location.reload();
        } else {
            const error = await response.json();
            showToast(error.error || 'Login failed', 'error');
        }
    } catch (error) {
        console.error('Login error:', error);
        showToast('Login failed. Please try again.', 'error');
    }
});

// Handle registration
document.getElementById('registerForm')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    
    const userData = {
        full_name: document.getElementById('regFullName').value,
        username: document.getElementById('regUsername').value,
        email: document.getElementById('regEmail').value,
        password: document.getElementById('regPassword').value,
        role: document.getElementById('regRole').value
    };
    
    try {
        const response = await fetch('/api/register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(userData)
        });
        
        if (response.ok) {
            showToast('Registration successful! Please login.', 'success');
            bootstrap.Modal.getInstance(document.getElementById('registerModal')).hide();
            document.getElementById('registerForm').reset();
        } else {
            const error = await response.json();
            showToast(error.error || 'Registration failed', 'error');
        }
    } catch (error) {
        console.error('Registration error:', error);
        showToast('Registration failed. Please try again.', 'error');
    }
});

// Handle logout
document.getElementById('logoutBtn')?.addEventListener('click', async () => {
    await fetch('/api/logout', { method: 'POST' });
    localStorage.clear();
    location.reload();
});

// Update UI based on login status
function updateUIForLoggedInUser(user) {
    const authButtons = document.getElementById('authButtons');
    const userMenu = document.getElementById('userMenu');
    const userName = document.getElementById('userName');
    
    if (user) {
        authButtons.style.display = 'none';
        userMenu.style.display = 'block';
        userName.textContent = user.username;
        
        // Show publisher-specific buttons if role is publisher/admin
        if (user.role === 'publisher' || user.role === 'admin') {
            const publisherBtn = document.createElement('a');
            publisherBtn.href = '/publisher-dashboard.html';
            publisherBtn.className = 'nav-link text-white';
            publisherBtn.innerHTML = '<i class="fas fa-building"></i> Publisher Portal';
            document.querySelector('.navbar-nav').appendChild(publisherBtn);
        }
    }
}

// Check if user is logged in on page load
async function checkAuth() {
    try {
        const response = await fetch('/api/me');
        if (response.ok) {
            const user = await response.json();
            updateUIForLoggedInUser(user);
        }
    } catch (error) {
        console.error('Auth check error:', error);
    }
}

// Run on load
document.addEventListener('DOMContentLoaded', checkAuth);