#!/usr/bin/env python3
"""
MSP Business Intelligence Web Application
Provides insights for MSP growth and IT budget optimization
"""

from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, send_file
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
import pandas as pd
import json
from datetime import datetime, timedelta
import random
from dataclasses import dataclass
from typing import List, Dict, Optional
import sqlite3
import os
import logging
from logging.handlers import RotatingFileHandler
import csv
# import pdfkit
# from flask import make_response
import io

# Initialize Flask App
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-2024')

# Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///msp_data.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# PDF_CONFIG = pdfkit.configuration(wkhtmltopdf='/usr/bin/wkhtmltopdf')

# Initialize Extensions
csrf = CSRFProtect(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Setup Logging
if not os.path.exists('logs'):
    os.makedirs('logs')
file_handler = RotatingFileHandler('logs/msp_app.log', maxBytes=10240, backupCount=10)
file_handler.setFormatter(logging.Formatter(
    '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
))
file_handler.setLevel(logging.INFO)
app.logger.addHandler(file_handler)
app.logger.setLevel(logging.INFO)
app.logger.info('MSP Application Startup')


# Data Models
@dataclass
class Client:
    id: int
    name: str
    monthly_revenue: float
    contract_value: float
    start_date: str
    end_date: str
    status: str
    industry: str
    service_tier: str
    support_tickets: int
    satisfaction_score: float
    account_manager: str
    notes: str


@dataclass
class ServiceMetric:
    id: int
    client_id: int
    service_type: str
    monthly_cost: float
    utilization: float
    profit_margin: float


@dataclass
class SoftwareAsset:
    id: int
    name: str
    vendor: str
    category: str
    monthly_cost: float
    licenses: int
    active_users: int
    department: str
    renewal_date: str
    contract_details: str


class User(UserMixin):
    def __init__(self, id, username, email, role):
        self.id = id
        self.username = username
        self.email = email
        self.role = role


class MSPDatabase:
    def __init__(self):
        self.init_database()
        # self.populate_sample_data()

    def init_database(self):
        """Initialize SQLite database with required tables"""
        self.conn = sqlite3.connect('msp_data.db', check_same_thread=False)

        # Users table
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'user',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Clients table with additional fields
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                monthly_revenue REAL,
                contract_value REAL,
                start_date TEXT,
                end_date TEXT,
                status TEXT,
                industry TEXT,
                service_tier TEXT,
                support_tickets INTEGER DEFAULT 0,
                satisfaction_score REAL DEFAULT 0,
                account_manager TEXT,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Service metrics table
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS service_metrics (
                id INTEGER PRIMARY KEY,
                client_id INTEGER,
                service_type TEXT,
                monthly_cost REAL,
                utilization REAL,
                profit_margin REAL,
                FOREIGN KEY (client_id) REFERENCES clients (id)
            )
        ''')

        # Software assets table with additional fields
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS software_assets (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                vendor TEXT,
                category TEXT,
                monthly_cost REAL,
                licenses INTEGER,
                active_users INTEGER,
                department TEXT,
                renewal_date TEXT,
                contract_details TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Audit log table
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                action TEXT,
                table_name TEXT,
                record_id INTEGER,
                changes TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
        ''')

        # Create indexes for better performance
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_clients_status ON clients(status)')
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_clients_industry ON clients(industry)')
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_software_department ON software_assets(department)')
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_software_renewal ON software_assets(renewal_date)')

        self.conn.commit()

    def populate_sample_data(self):
        """Create only admin user, no sample data"""
        # Check if admin user exists
        cursor = self.conn.execute('SELECT COUNT(*) FROM users WHERE username = "admin"')
        if cursor.fetchone()[0] == 0:
            # Create admin user only
            password_hash = generate_password_hash('admin123')
            self.conn.execute('''
                INSERT INTO users (username, email, password_hash, role)
                VALUES (?, ?, ?, ?)
            ''', ('admin', 'admin@msp.com', password_hash, 'admin'))
            self.conn.commit()

        # REMOVE all the sample client and software data insertion code

    def get_clients(self, filters=None):
        """Retrieve clients with optional filtering"""
        query = 'SELECT * FROM clients WHERE 1=1'
        params = []

        if filters:
            if filters.get('status'):
                query += ' AND status = ?'
                params.append(filters['status'])
            if filters.get('industry'):
                query += ' AND industry = ?'
                params.append(filters['industry'])
            if filters.get('service_tier'):
                query += ' AND service_tier = ?'
                params.append(filters['service_tier'])

        query += ' ORDER BY name'
        cursor = self.conn.execute(query, params)
        return cursor.fetchall()

    def get_client(self, client_id):
        """Get a single client by ID"""
        cursor = self.conn.execute('SELECT * FROM clients WHERE id = ?', (client_id,))
        return cursor.fetchone()

    def add_client(self, client_data):
        """Add a new client - FIXED VERSION"""
        query = '''
            INSERT INTO clients (
                name, monthly_revenue, contract_value, start_date, end_date,
                status, industry, service_tier, support_tickets, satisfaction_score,
                account_manager, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        '''

        # Ensure proper data types and handle empty values
        formatted_data = (
            str(client_data[0] or ''),  # name
            float(client_data[1] or 0),  # monthly_revenue
            float(client_data[2] or 0),  # contract_value
            str(client_data[3] or ''),  # start_date
            str(client_data[4] or ''),  # end_date
            str(client_data[5] or 'Active'),  # status
            str(client_data[6] or ''),  # industry
            str(client_data[7] or 'Standard'),  # service_tier
            int(client_data[8] or 0),  # support_tickets
            float(client_data[9] or 4.0),  # satisfaction_score
            str(client_data[10] or ''),  # account_manager
            str(client_data[11] or '')  # notes
        )

        try:
            self.conn.execute(query, formatted_data)
            self.conn.commit()
            return self.conn.execute('SELECT last_insert_rowid()').fetchone()[0]
        except Exception as e:
            self.conn.rollback()
            raise e

    def update_client(self, client_id, client_data):
        """Update an existing client - FIXED VERSION"""
        query = '''
            UPDATE clients SET 
                name=?, monthly_revenue=?, contract_value=?, start_date=?, end_date=?,
                status=?, industry=?, service_tier=?, support_tickets=?, satisfaction_score=?, 
                account_manager=?, notes=?, updated_at=CURRENT_TIMESTAMP 
            WHERE id=?
        '''

        formatted_data = (
            str(client_data[0] or ''),  # name
            float(client_data[1] or 0),  # monthly_revenue
            float(client_data[2] or 0),  # contract_value
            str(client_data[3] or ''),  # start_date
            str(client_data[4] or ''),  # end_date
            str(client_data[5] or 'Active'),  # status
            str(client_data[6] or ''),  # industry
            str(client_data[7] or 'Standard'),  # service_tier
            int(client_data[8] or 0),  # support_tickets
            float(client_data[9] or 4.0),  # satisfaction_score
            str(client_data[10] or ''),  # account_manager
            str(client_data[11] or ''),  # notes
            client_id  # id for WHERE clause
        )

        try:
            self.conn.execute(query, formatted_data)
            self.conn.commit()
        except Exception as e:
            self.conn.rollback()
            raise e

    def delete_client(self, client_id):
        """Delete a client"""
        self.conn.execute('DELETE FROM clients WHERE id=?', (client_id,))
        self.conn.commit()

    def get_client_profitability(self):
        """Calculate client profitability metrics"""
        query = '''
            SELECT c.id, c.name, c.monthly_revenue,
                   AVG(sm.monthly_cost) as avg_service_cost,
                   AVG(sm.profit_margin) as avg_profit_margin,
                   c.satisfaction_score, c.support_tickets
            FROM clients c
            LEFT JOIN service_metrics sm ON c.id = sm.client_id
            WHERE c.status = 'Active'
            GROUP BY c.id, c.name, c.monthly_revenue, c.satisfaction_score, c.support_tickets
        '''
        cursor = self.conn.execute(query)

        # Convert to proper data types
        results = []
        for row in cursor.fetchall():
            row_list = list(row)
            # Convert numeric fields
            row_list[2] = float(row_list[2]) if row_list[2] is not None else 0.0  # monthly_revenue
            row_list[3] = float(row_list[3]) if row_list[3] is not None else 0.0  # avg_service_cost
            row_list[4] = float(row_list[4]) if row_list[4] is not None else 0.25  # avg_profit_margin
            row_list[5] = float(row_list[5]) if row_list[5] is not None else 0.0  # satisfaction_score
            row_list[6] = int(row_list[6]) if row_list[6] is not None else 0  # support_tickets
            results.append(tuple(row_list))

        return results

    # In the MSPDatabase class, update the get_software_assets method:

    def get_software_asset(self, asset_id):
        """Get a single software asset by ID"""
        cursor = self.conn.execute('SELECT * FROM software_assets WHERE id = ?', (asset_id,))
        row = cursor.fetchone()
        if row:
            # Get column names
            column_names = [description[0] for description in cursor.description]
            asset_dict = dict(zip(column_names, row))

            # Convert numeric fields to appropriate types
            try:
                asset_dict['monthly_cost'] = float(asset_dict['monthly_cost']) if asset_dict[
                                                                                      'monthly_cost'] is not None else 0.0
            except (ValueError, TypeError):
                asset_dict['monthly_cost'] = 0.0

            try:
                asset_dict['licenses'] = int(asset_dict['licenses']) if asset_dict['licenses'] is not None else 0
            except (ValueError, TypeError):
                asset_dict['licenses'] = 0

            try:
                asset_dict['active_users'] = int(asset_dict['active_users']) if asset_dict[
                                                                                    'active_users'] is not None else 0
            except (ValueError, TypeError):
                asset_dict['active_users'] = 0

            return asset_dict
        return None

    def add_software_asset(self, asset_data):
        """Add a new software asset"""
        query = '''
            INSERT INTO software_assets (name, vendor, category, monthly_cost, licenses, 
            active_users, department, renewal_date, contract_details)
            VALUES (?,?,?,?,?,?,?,?,?)
        '''
        # Ensure all values are properly formatted
        formatted_data = (
            asset_data[0],  # name
            asset_data[1],  # vendor
            asset_data[2],  # category
            float(asset_data[3]),  # monthly_cost
            int(asset_data[4]),  # licenses
            int(asset_data[5]),  # active_users
            asset_data[6],  # department
            asset_data[7],  # renewal_date
            asset_data[8]  # contract_details
        )
        self.conn.execute(query, formatted_data)
        self.conn.commit()
        return self.conn.execute('SELECT last_insert_rowid()').fetchone()[0]

    def update_software_asset(self, asset_id, asset_data):
        """Update an existing software asset"""
        query = '''
            UPDATE software_assets SET name=?, vendor=?, category=?, monthly_cost=?, licenses=?,
            active_users=?, department=?, renewal_date=?, contract_details=?, updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        '''
        # Ensure all values are properly formatted
        formatted_data = (
            asset_data[0],  # name
            asset_data[1],  # vendor
            asset_data[2],  # category
            float(asset_data[3]),  # monthly_cost
            int(asset_data[4]),  # licenses
            int(asset_data[5]),  # active_users
            asset_data[6],  # department
            asset_data[7],  # renewal_date
            asset_data[8],  # contract_details
            asset_id  # id for WHERE clause
        )
        self.conn.execute(query, formatted_data)
        self.conn.commit()

    def delete_software_asset(self, asset_id):
        """Delete a software asset"""
        self.conn.execute('DELETE FROM software_assets WHERE id=?', (asset_id,))
        self.conn.commit()

    def get_revenue_trends(self):
        """Generate revenue trend data"""
        # Simulated monthly revenue data
        months = []
        current_date = datetime.now()
        for i in range(12):
            date = current_date - timedelta(days=30 * i)
            months.insert(0, date.strftime('%Y-%m'))

        base_revenue = 85000
        revenues = []
        for i, month in enumerate(months):
            # Simulate growth trend with some variance
            growth = i * 0.03
            variance = random.uniform(-0.1, 0.1)
            revenue = base_revenue * (1 + growth + variance)
            revenues.append(int(revenue))

        return list(zip(months, revenues))

    def get_user_by_username(self, username):
        """Get user by username"""
        cursor = self.conn.execute('SELECT * FROM users WHERE username = ?', (username,))
        return cursor.fetchone()

    def add_user(self, username, email, password_hash, role='user'):
        """Add a new user"""
        self.conn.execute(
            'INSERT INTO users (username, email, password_hash, role) VALUES (?, ?, ?, ?)',
            (username, email, password_hash, role)
        )
        self.conn.commit()

    def log_audit(self, user_id, action, table_name, record_id, changes):
        """Log an audit trail entry"""
        self.conn.execute(
            'INSERT INTO audit_log (user_id, action, table_name, record_id, changes) VALUES (?, ?, ?, ?, ?)',
            (user_id, action, table_name, record_id, json.dumps(changes))
        )
        self.conn.commit()

    # In the MSPDatabase class, update the get_software_assets method:

    # Update the get_software_assets method to return dictionaries:

    def get_software_assets(self, filters=None):
        """Get software assets with optional filtering"""
        query = 'SELECT * FROM software_assets WHERE 1=1'
        params = []

        if filters:
            if filters.get('department'):
                query += ' AND department = ?'
                params.append(filters['department'])
            if filters.get('category'):
                query += ' AND category = ?'
                params.append(filters['category'])

        query += ' ORDER BY name'
        cursor = self.conn.execute(query, params)

        # Get column names
        column_names = [description[0] for description in cursor.description]

        # Convert to dictionaries with proper data types
        assets = []
        for row in cursor.fetchall():
            asset_dict = dict(zip(column_names, row))

            # Convert numeric fields to appropriate types
            try:
                asset_dict['monthly_cost'] = float(asset_dict['monthly_cost']) if asset_dict[
                                                                                      'monthly_cost'] is not None else 0.0
            except (ValueError, TypeError):
                asset_dict['monthly_cost'] = 0.0

            try:
                asset_dict['licenses'] = int(asset_dict['licenses']) if asset_dict['licenses'] is not None else 0
            except (ValueError, TypeError):
                asset_dict['licenses'] = 0

            try:
                asset_dict['active_users'] = int(asset_dict['active_users']) if asset_dict[
                                                                                    'active_users'] is not None else 0
            except (ValueError, TypeError):
                asset_dict['active_users'] = 0

            assets.append(asset_dict)

        return assets

    # Update the get_clients method to return dictionaries:

    def get_clients(self, filters=None):
        """Retrieve clients with optional filtering"""
        query = 'SELECT * FROM clients WHERE 1=1'
        params = []

        if filters:
            if filters.get('status'):
                query += ' AND status = ?'
                params.append(filters['status'])
            if filters.get('industry'):
                query += ' AND industry = ?'
                params.append(filters['industry'])
            if filters.get('service_tier'):
                query += ' AND service_tier = ?'
                params.append(filters['service_tier'])

        query += ' ORDER BY name'
        cursor = self.conn.execute(query, params)

        # Get column names
        column_names = [description[0] for description in cursor.description]

        # Convert to dictionaries with proper data types
        clients = []
        for row in cursor.fetchall():
            client_dict = dict(zip(column_names, row))

            # Convert numeric fields to appropriate types
            try:
                client_dict['monthly_revenue'] = float(client_dict['monthly_revenue']) if client_dict[
                                                                                              'monthly_revenue'] is not None else 0.0
            except (ValueError, TypeError):
                client_dict['monthly_revenue'] = 0.0

            try:
                client_dict['contract_value'] = float(client_dict['contract_value']) if client_dict[
                                                                                            'contract_value'] is not None else 0.0
            except (ValueError, TypeError):
                client_dict['contract_value'] = 0.0

            try:
                client_dict['support_tickets'] = int(client_dict['support_tickets']) if client_dict[
                                                                                            'support_tickets'] is not None else 0
            except (ValueError, TypeError):
                client_dict['support_tickets'] = 0

            try:
                client_dict['satisfaction_score'] = float(client_dict['satisfaction_score']) if client_dict[
                                                                                                    'satisfaction_score'] is not None else 0.0
            except (ValueError, TypeError):
                client_dict['satisfaction_score'] = 0.0

            clients.append(client_dict)

        return clients


# Initialize Database
db = MSPDatabase()


# User loader callback
@login_manager.user_loader
def load_user(user_id):
    user_data = db.conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    if user_data:
        return User(user_data[0], user_data[1], user_data[2], user_data[4])
    return None


# Authentication Routes
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = bool(request.form.get('remember'))

        user_data = db.get_user_by_username(username)
        if user_data and check_password_hash(user_data[3], password):
            user = User(user_data[0], user_data[1], user_data[2], user_data[4])
            login_user(user, remember=remember)
            next_page = request.args.get('next')
            app.logger.info(f'User {username} logged in successfully')
            return redirect(next_page or url_for('dashboard'))
        else:
            flash('Invalid username or password', 'danger')
            app.logger.warning(f'Failed login attempt for username: {username}')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    app.logger.info(f'User {current_user.username} logged out')
    logout_user()
    return redirect(url_for('login'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        if password != confirm_password:
            flash('Passwords do not match', 'danger')
            return render_template('register.html')

        if db.get_user_by_username(username):
            flash('Username already exists', 'danger')
            return render_template('register.html')

        password_hash = generate_password_hash(password)
        db.add_user(username, email, password_hash)
        flash('Registration successful. Please log in.', 'success')
        app.logger.info(f'New user registered: {username}')
        return redirect(url_for('login'))

    return render_template('register.html')


# Main Application Routes
@app.route('/')
@login_required
def dashboard():
    """Main dashboard - show empty state if no data"""
    clients = db.get_clients()
    software = db.get_software_assets()

    # Check if we have data to show
    has_data = len(clients) > 0 or len(software) > 0

    return render_template('dashboard.html', has_data=has_data, clients_count=len(clients),
                           software_count=len(software))


@app.route('/api/client-profitability')
@login_required
def api_client_profitability():
    """API endpoint for client profitability data"""
    data = db.get_client_profitability()

    clients = []
    for row in data:
        profit = row[2] * (row[4] if row[4] else 0.25)
        clients.append({
            'id': row[0],
            'name': row[1],
            'revenue': row[2],
            'avg_service_cost': row[3] if row[3] else 0,
            'profit_margin': row[4] if row[4] else 0.25,
            'profit': profit,
            'satisfaction': row[5],
            'tickets': row[6],
            'health_score': calculate_client_health(row[5], row[6], profit)
        })

    return jsonify(clients)


@app.route('/api/revenue-trends')
@login_required
def api_revenue_trends():
    """API endpoint for revenue trends"""
    data = db.get_revenue_trends()
    return jsonify({
        'months': [item[0] for item in data],
        'revenues': [item[1] for item in data]
    })


@app.route('/api/software-optimization')
@login_required
def api_software_optimization():
    """API endpoint for software optimization data"""
    data = db.get_software_assets()

    software = []
    for asset in data:  # Now using dictionary access
        utilization_rate = (asset['active_users'] / asset['licenses'] * 100) if asset['licenses'] > 0 else 0
        waste = max(0, asset['licenses'] - asset['active_users']) * (asset['monthly_cost'] / asset['licenses']) if \
            asset['licenses'] > 0 else 0

        software.append({
            'id': asset['id'],
            'name': asset['name'],
            'vendor': asset['vendor'],
            'category': asset['category'],
            'monthly_cost': asset['monthly_cost'],
            'licenses': asset['licenses'],
            'active_users': asset['active_users'],
            'department': asset['department'],
            'renewal_date': asset['renewal_date'],
            'contract_details': asset['contract_details'],
            'utilization_rate': utilization_rate,
            'waste_cost': waste,
            'optimization_score': calculate_optimization_score(utilization_rate, waste)
        })

    return jsonify(software)


@app.route('/api/department-spend')
@login_required
def api_department_spend():
    """API endpoint for department spending analysis - FIXED VERSION"""
    try:
        software_assets = db.get_software_assets()

        dept_spend = {}

        for asset in software_assets:
            # Use dictionary access with safe defaults
            dept = asset.get('department', 'Uncategorized')
            cost = asset.get('monthly_cost', 0)

            # Ensure department is a string and cost is a float
            dept = str(dept) if dept else 'Uncategorized'
            try:
                cost = float(cost) if cost is not None else 0.0
            except (ValueError, TypeError):
                cost = 0.0

            if dept not in dept_spend:
                dept_spend[dept] = {
                    'total_cost': 0.0,
                    'software_count': 0,
                    'department': dept
                }

            dept_spend[dept]['total_cost'] += cost
            dept_spend[dept]['software_count'] += 1

        # Convert to list and calculate average cost
        departments = []
        for dept, data in dept_spend.items():
            avg_cost = data['total_cost'] / data['software_count'] if data['software_count'] > 0 else 0
            departments.append({
                'department': dept,
                'total_spend': round(data['total_cost'], 2),
                'software_count': data['software_count'],
                'avg_cost_per_software': round(avg_cost, 2)
            })

        # Sort by total spend (highest first)
        departments.sort(key=lambda x: x['total_spend'], reverse=True)

        app.logger.info(f'Department spend data: {departments}')
        return jsonify(departments)

    except Exception as e:
        app.logger.error(f'Error in department spend API: {str(e)}')
        return jsonify({'error': 'Failed to load department spending data'}), 500

@app.route('/clients')
@login_required
def clients_page():
    """Client management page - show empty state if no clients"""
    status_filter = request.args.get('status')
    industry_filter = request.args.get('industry')

    filters = {}
    if status_filter:
        filters['status'] = status_filter
    if industry_filter:
        filters['industry'] = industry_filter

    clients = db.get_clients(filters)
    return render_template('clients.html', clients=clients, filters=filters, has_clients=len(clients) > 0)


@app.route('/software')
@login_required
def software_page():
    """Software asset management page - show empty state if no software"""
    department_filter = request.args.get('department')
    category_filter = request.args.get('category')

    filters = {}
    if department_filter:
        filters['department'] = department_filter
    if category_filter:
        filters['category'] = category_filter

    software = db.get_software_assets(filters)
    return render_template('software.html', software=software, filters=filters, has_software=len(software) > 0)


@app.route('/client/add', methods=['GET', 'POST'])
@login_required
def add_client():
    """Add a new client with better error handling"""
    if request.method == 'POST':
        try:
            # Collect form data with proper defaults
            client_data = (
                request.form.get('name', '').strip(),
                request.form.get('monthly_revenue', 0),
                request.form.get('contract_value', 0),
                request.form.get('start_date', ''),
                request.form.get('end_date', ''),
                request.form.get('status', 'Active'),
                request.form.get('industry', ''),
                request.form.get('service_tier', 'Standard'),
                request.form.get('support_tickets', 0),
                request.form.get('satisfaction_score', 4.0),
                request.form.get('account_manager', '').strip(),
                request.form.get('notes', '').strip()
            )

            # Validate required fields
            if not client_data[0]:  # name
                flash('Client name is required', 'danger')
                return render_template('client_form.html', client=None, action='Add')

            if not client_data[3] or not client_data[4]:  # dates
                flash('Start date and end date are required', 'danger')
                return render_template('client_form.html', client=None, action='Add')

            client_id = db.add_client(client_data)
            flash('Client added successfully!', 'success')
            app.logger.info(f'Client {client_data[0]} added by {current_user.username}')
            return redirect(url_for('clients_page'))

        except Exception as e:
            error_msg = f'Error adding client: {str(e)}'
            flash(error_msg, 'danger')
            app.logger.error(error_msg)
            # Return form with previous data on error
            form_data = {
                'name': request.form.get('name', ''),
                'monthly_revenue': request.form.get('monthly_revenue', ''),
                'contract_value': request.form.get('contract_value', ''),
                'start_date': request.form.get('start_date', ''),
                'end_date': request.form.get('end_date', ''),
                'status': request.form.get('status', ''),
                'industry': request.form.get('industry', ''),
                'service_tier': request.form.get('service_tier', ''),
                'support_tickets': request.form.get('support_tickets', ''),
                'satisfaction_score': request.form.get('satisfaction_score', ''),
                'account_manager': request.form.get('account_manager', ''),
                'notes': request.form.get('notes', '')
            }
            return render_template('client_form.html', client=form_data, action='Add')

    return render_template('client_form.html', client=None, action='Add')


@app.route('/client/edit/<int:client_id>', methods=['GET', 'POST'])
@login_required
def edit_client(client_id):
    """Edit an existing client"""
    client = db.get_client(client_id)
    if not client:
        flash('Client not found', 'danger')
        return redirect(url_for('clients_page'))

    if request.method == 'POST':
        try:
            client_data = (
                request.form['name'],
                float(request.form['monthly_revenue']),
                float(request.form['contract_value']),
                request.form['start_date'],
                request.form['end_date'],
                request.form['status'],
                request.form['industry'],
                request.form['service_tier'],
                int(request.form['support_tickets']),
                float(request.form['satisfaction_score']),
                request.form['account_manager'],
                request.form['notes']
            )

            db.update_client(client_id, client_data)
            db.log_audit(
                current_user.id,
                'UPDATE',
                'clients',
                client_id,
                {'details': f'Updated client: {request.form["name"]}'}
            )

            flash('Client updated successfully', 'success')
            app.logger.info(f'Client {request.form["name"]} updated by {current_user.username}')
            return redirect(url_for('clients_page'))
        except Exception as e:
            flash(f'Error updating client: {str(e)}', 'danger')
            app.logger.error(f'Error updating client: {str(e)}')

    return render_template('client_form.html', client=client, action='Edit')


@app.route('/client/delete/<int:client_id>', methods=['POST'])
@login_required
def delete_client(client_id):
    """Delete a client"""
    try:
        client = db.get_client(client_id)
        if client:
            db.delete_client(client_id)
            db.log_audit(
                current_user.id,
                'DELETE',
                'clients',
                client_id,
                {'details': f'Deleted client: {client[1]}'}
            )
            flash('Client deleted successfully', 'success')
            app.logger.info(f'Client {client[1]} deleted by {current_user.username}')
        else:
            flash('Client not found', 'danger')
    except Exception as e:
        flash(f'Error deleting client: {str(e)}', 'danger')
        app.logger.error(f'Error deleting client: {str(e)}')

    return redirect(url_for('clients_page'))


@app.route('/clients/export')
@login_required
def export_clients():
    """Export clients to CSV"""
    try:
        clients = db.get_clients()

        output = io.StringIO()
        writer = csv.writer(output)

        # Write header
        writer.writerow(['ID', 'Name', 'Monthly Revenue', 'Contract Value', 'Start Date', 'End Date',
                         'Status', 'Industry', 'Service Tier', 'Support Tickets', 'Satisfaction Score',
                         'Account Manager', 'Notes'])

        # Write data - clients are now dictionaries
        for client in clients:
            writer.writerow([
                client['id'],
                client['name'],
                client['monthly_revenue'],
                client['contract_value'],
                client['start_date'],
                client['end_date'],
                client['status'],
                client['industry'],
                client['service_tier'],
                client['support_tickets'],
                client['satisfaction_score'],
                client['account_manager'],
                client['notes']
            ])

        output.seek(0)

        db.log_audit(
            current_user.id,
            'EXPORT',
            'clients',
            None,
            {'details': 'Exported clients to CSV'}
        )

        app.logger.info(f'Clients exported by {current_user.username}')
        return send_file(
            io.BytesIO(output.getvalue().encode('utf-8')),
            mimetype='text/csv',
            as_attachment=True,
            download_name=f'clients_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
        )
    except Exception as e:
        flash(f'Error exporting clients: {str(e)}', 'danger')
        app.logger.error(f'Error exporting clients: {str(e)}')
        return redirect(url_for('clients_page'))


@app.route('/software/add', methods=['GET', 'POST'])
@login_required
def add_software():
    """Add a new software asset"""
    if request.method == 'POST':
        try:
            asset_data = (
                request.form['name'],
                request.form['vendor'],
                request.form['category'],
                float(request.form['monthly_cost']),
                int(request.form['licenses']),
                int(request.form['active_users']),
                request.form['department'],
                request.form['renewal_date'],
                request.form['contract_details']
            )

            asset_id = db.add_software_asset(asset_data)
            db.log_audit(
                current_user.id,
                'CREATE',
                'software_assets',
                asset_id,
                {'details': f'Added software: {request.form["name"]}'}
            )

            flash('Software asset added successfully', 'success')
            app.logger.info(f'Software {request.form["name"]} added by {current_user.username}')
            return redirect(url_for('software_page'))
        except Exception as e:
            flash(f'Error adding software asset: {str(e)}', 'danger')
            app.logger.error(f'Error adding software asset: {str(e)}')

    return render_template('software_form.html', software=None, action='Add')


@app.route('/software/edit/<int:asset_id>', methods=['GET', 'POST'])
@login_required
def edit_software(asset_id):
    """Edit an existing software asset"""
    software = db.get_software_asset(asset_id)  # Use the fixed method
    if not software:
        flash('Software asset not found', 'danger')
        return redirect(url_for('software_page'))

    if request.method == 'POST':
        try:
            asset_data = (
                request.form['name'],
                request.form['vendor'],
                request.form['category'],
                float(request.form['monthly_cost']),
                int(request.form['licenses']),
                int(request.form['active_users']),
                request.form['department'],
                request.form['renewal_date'],
                request.form['contract_details']
            )

            db.update_software_asset(asset_id, asset_data)
            db.log_audit(
                current_user.id,
                'UPDATE',
                'software_assets',
                asset_id,
                {'details': f'Updated software: {request.form["name"]}'}
            )

            flash('Software asset updated successfully', 'success')
            app.logger.info(f'Software {request.form["name"]} updated by {current_user.username}')
            return redirect(url_for('software_page'))
        except Exception as e:
            flash(f'Error updating software asset: {str(e)}', 'danger')
            app.logger.error(f'Error updating software asset: {str(e)}')

    return render_template('software_form.html', software=software, action='Edit')


@app.route('/software/delete/<int:asset_id>', methods=['POST'])
@login_required
def delete_software(asset_id):
    """Delete a software asset"""
    try:
        software = db.get_software_asset(asset_id)
        if software:
            db.delete_software_asset(asset_id)
            db.log_audit(
                current_user.id,
                'DELETE',
                'software_assets',
                asset_id,
                {'details': f'Deleted software: {software[1]}'}
            )
            flash('Software asset deleted successfully', 'success')
            app.logger.info(f'Software {software[1]} deleted by {current_user.username}')
        else:
            flash('Software asset not found', 'danger')
    except Exception as e:
        flash(f'Error deleting software asset: {str(e)}', 'danger')
        app.logger.error(f'Error deleting software asset: {str(e)}')

    return redirect(url_for('software_page'))


@app.route('/software/export')
@login_required
def export_software():
    """Export software assets to CSV"""
    try:
        software = db.get_software_assets()

        output = io.StringIO()
        writer = csv.writer(output)

        # Write header
        writer.writerow(['ID', 'Name', 'Vendor', 'Category', 'Monthly Cost', 'Licenses',
                         'Active Users', 'Department', 'Renewal Date', 'Contract Details'])

        # Write data
        for asset in software:
            writer.writerow(asset)

        output.seek(0)

        db.log_audit(
            current_user.id,
            'EXPORT',
            'software_assets',
            None,
            {'details': 'Exported software assets to CSV'}
        )

        app.logger.info(f'Software assets exported by {current_user.username}')
        return send_file(
            io.BytesIO(output.getvalue().encode('utf-8')),
            mimetype='text/csv',
            as_attachment=True,
            download_name=f'software_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
        )
    except Exception as e:
        flash(f'Error exporting software assets: {str(e)}', 'danger')
        app.logger.error(f'Error exporting software assets: {str(e)}')
        return redirect(url_for('software_page'))


# ===== REPORT GENERATION ROUTES =====

@app.route('/reports')
@login_required
def reports_page():
    """Reports and analytics page"""
    return render_template('reports.html')


@app.route('/api/generate-report/<report_type>')
@login_required
def generate_report(report_type):
    """Generate reports based on type"""
    try:
        if report_type == 'client-performance':
            return generate_client_performance_report()
        elif report_type == 'financial-summary':
            return generate_financial_summary_report()
        elif report_type == 'software-utilization':
            return generate_software_utilization_report()
        elif report_type == 'sales-opportunity':
            return generate_sales_opportunity_report()
        elif report_type == 'it-optimization':
            return generate_it_optimization_report()
        #elif report_type == 'marketing-intelligence':
            #return generate_marketing_intelligence_report()
        else:
            return jsonify({'error': 'Invalid report type'}), 400
    except Exception as e:
        app.logger.error(f'Error generating report: {str(e)}')
        return jsonify({'error': 'Failed to generate report'}), 500

@app.route('/api/export-report/<report_type>/<format_type>')
@login_required
def export_report(report_type, format_type):
    """Export reports in different formats"""
    try:
        if format_type == 'csv':
            return export_report_csv(report_type)
        elif format_type == 'excel':
            return export_report_excel(report_type)
        else:
            return jsonify({'error': 'Invalid format'}), 400
    except Exception as e:
        app.logger.error(f'Error exporting report: {str(e)}')
        return jsonify({'error': 'Failed to export report'}), 500


# ===== REPORT GENERATION FUNCTIONS =====

def generate_client_performance_report():
    """Generate client performance report"""
    clients = db.get_clients()

    report_data = []
    for client in clients:
        # Calculate profitability metrics
        profit_margin = 0.25  # Simplified calculation
        monthly_profit = client['monthly_revenue'] * profit_margin
        health_score = calculate_client_health(
            client['satisfaction_score'],
            client['support_tickets'],
            monthly_profit
        )

        report_data.append({
            'client_name': client['name'],
            'industry': client['industry'],
            'service_tier': client['service_tier'],
            'status': client['status'],
            'monthly_revenue': client['monthly_revenue'],
            'contract_value': client['contract_value'],
            'support_tickets': client['support_tickets'],
            'satisfaction_score': client['satisfaction_score'],
            'monthly_profit': monthly_profit,
            'profit_margin': f"{profit_margin * 100:.1f}%",
            'health_score': f"{health_score:.0f}",
            'health_status': get_health_status(health_score),
            'account_manager': client['account_manager'] or 'Not Assigned'
        })

    # Sort by revenue (highest first)
    report_data.sort(key=lambda x: x['monthly_revenue'], reverse=True)

    # Calculate summary statistics
    total_revenue = sum(c['monthly_revenue'] for c in report_data if c['status'] == 'Active')
    total_profit = sum(c['monthly_profit'] for c in report_data if c['status'] == 'Active')
    active_clients = len([c for c in report_data if c['status'] == 'Active'])
    avg_satisfaction = sum(c['satisfaction_score'] for c in report_data if
                           c['status'] == 'Active') / active_clients if active_clients else 0

    summary = {
        'total_revenue': total_revenue,
        'total_profit': total_profit,
        'active_clients': active_clients,
        'avg_satisfaction': avg_satisfaction,
        'generated_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'report_period': 'Current Month'
    }

    return jsonify({
        'report_type': 'client_performance',
        'summary': summary,
        'data': report_data,
        'total_records': len(report_data)
    })


def generate_financial_summary_report():
    """Generate comprehensive financial summary report"""
    clients = db.get_clients()
    software_assets = db.get_software_assets()

    # Filter active clients
    active_clients = [c for c in clients if c.get('status') == 'Active']

    # Revenue calculations
    total_monthly_revenue = sum(c.get('monthly_revenue', 0) for c in active_clients)
    total_contract_value = sum(c.get('contract_value', 0) for c in active_clients)

    # Cost calculations
    total_software_costs = sum(s.get('monthly_cost', 0) for s in software_assets)

    # Staff costs estimation (simplified - 60% of revenue for MSP typical costs)
    estimated_staff_costs = total_monthly_revenue * 0.60
    total_operating_costs = total_software_costs + estimated_staff_costs

    # Profitability calculations
    gross_profit = total_monthly_revenue - total_operating_costs
    profit_margin = (gross_profit / total_monthly_revenue * 100) if total_monthly_revenue > 0 else 0

    # Client metrics
    clients_by_tier = {}
    clients_by_industry = {}
    revenue_by_tier = {}

    for client in active_clients:
        tier = client.get('service_tier', 'Unknown')
        industry = client.get('industry', 'Unknown')

        clients_by_tier[tier] = clients_by_tier.get(tier, 0) + 1
        clients_by_industry[industry] = clients_by_industry.get(industry, 0) + 1
        revenue_by_tier[tier] = revenue_by_tier.get(tier, 0) + client.get('monthly_revenue', 0)

    # Software metrics by department and category
    software_by_department = {}
    software_by_category = {}
    cost_by_department = {}

    for asset in software_assets:
        dept = asset.get('department', 'Unknown')
        category = asset.get('category', 'Unknown')
        cost = asset.get('monthly_cost', 0)

        software_by_department[dept] = software_by_department.get(dept, 0) + 1
        software_by_category[category] = software_by_category.get(category, 0) + 1
        cost_by_department[dept] = cost_by_department.get(dept, 0) + cost

    # Calculate key financial ratios
    avg_revenue_per_client = total_monthly_revenue / len(active_clients) if active_clients else 0
    client_acquisition_cost = total_monthly_revenue * 0.10  # Simplified - 10% of revenue for sales/marketing

    report_data = {
        'financial_summary': {
            'total_monthly_revenue': total_monthly_revenue,
            'total_contract_value': total_contract_value,
            'total_software_costs': total_software_costs,
            'estimated_staff_costs': estimated_staff_costs,
            'total_operating_costs': total_operating_costs,
            'gross_profit': gross_profit,
            'profit_margin': profit_margin,
            'client_acquisition_cost': client_acquisition_cost,
            'avg_revenue_per_client': avg_revenue_per_client
        },
        'client_metrics': {
            'total_active_clients': len(active_clients),
            'total_all_clients': len(clients),
            'clients_by_tier': clients_by_tier,
            'clients_by_industry': clients_by_industry,
            'revenue_by_tier': revenue_by_tier
        },
        'software_metrics': {
            'total_software_assets': len(software_assets),
            'total_monthly_software_cost': total_software_costs,
            'software_by_department': software_by_department,
            'software_by_category': software_by_category,
            'cost_by_department': cost_by_department
        },
        'key_ratios': {
            'gross_profit_margin': f"{profit_margin:.1f}%",
            'revenue_per_client': avg_revenue_per_client,
            'software_cost_ratio': (
                        total_software_costs / total_monthly_revenue * 100) if total_monthly_revenue > 0 else 0,
            'client_retention_rate': '95%'  # This would need historical data
        }
    }

    return jsonify({
        'report_type': 'financial_summary',
        'generated_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'data': report_data,
        'summary': {
            'total_revenue': total_monthly_revenue,
            'total_profit': gross_profit,
            'profit_margin': f"{profit_margin:.1f}%",
            'active_clients': len(active_clients)
        }
    })


def generate_software_utilization_report():
    """Generate software utilization and optimization report"""
    software_assets = db.get_software_assets()

    report_data = []
    total_monthly_cost = 0
    total_potential_savings = 0

    for asset in software_assets:
        licenses = asset['licenses'] or 1  # Avoid division by zero
        active_users = asset['active_users'] or 0
        utilization_rate = (active_users / licenses) * 100 if licenses > 0 else 0

        # Calculate waste and optimization potential
        unused_licenses = max(0, licenses - active_users)
        cost_per_license = asset['monthly_cost'] / licenses if licenses > 0 else asset['monthly_cost']
        monthly_waste = unused_licenses * cost_per_license
        potential_savings = monthly_waste * 0.5  # Assume 50% can be saved

        optimization_priority = 'High' if utilization_rate < 50 else 'Medium' if utilization_rate < 70 else 'Low'

        # Renewal alert
        renewal_alert = ''
        if asset['renewal_date']:
            try:
                renewal_date = datetime.strptime(asset['renewal_date'], '%Y-%m-%d')
                days_until_renewal = (renewal_date - datetime.now()).days
                if days_until_renewal <= 30:
                    renewal_alert = f'Renewal in {days_until_renewal} days'
            except ValueError:
                pass

        report_data.append({
            'software_name': asset['name'],
            'vendor': asset['vendor'],
            'category': asset['category'],
            'department': asset['department'],
            'monthly_cost': asset['monthly_cost'],
            'total_licenses': licenses,
            'active_users': active_users,
            'utilization_rate': f"{utilization_rate:.1f}%",
            'unused_licenses': unused_licenses,
            'monthly_waste': monthly_waste,
            'potential_savings': potential_savings,
            'optimization_priority': optimization_priority,
            'renewal_date': asset['renewal_date'],
            'renewal_alert': renewal_alert
        })

        total_monthly_cost += asset['monthly_cost']
        total_potential_savings += potential_savings

    # Sort by potential savings (highest first)
    report_data.sort(key=lambda x: x['potential_savings'], reverse=True)

    summary = {
        'total_software_assets': len(software_assets),
        'total_monthly_cost': total_monthly_cost,
        'total_potential_savings': total_potential_savings,
        'avg_utilization_rate': sum(float(item['utilization_rate'].rstrip('%')) for item in report_data) / len(
            report_data) if report_data else 0,
        'high_priority_optimizations': len([item for item in report_data if item['optimization_priority'] == 'High']),
        'generated_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }

    return jsonify({
        'report_type': 'software_utilization',
        'summary': summary,
        'data': report_data,
        'total_records': len(report_data)
    })


def generate_sales_opportunity_report():
    """Generate sales and upsell opportunities report with improved logic"""
    clients = db.get_clients()

    opportunities = []

    for client in clients:
        if client.get('status') != 'Active':
            continue

        opportunity_score = 0
        reasons = []
        potential_revenue_increase = 0

        # Extract client data with safe defaults
        satisfaction = client.get('satisfaction_score', 0)
        current_tier = client.get('service_tier', 'Basic')
        monthly_revenue = client.get('monthly_revenue', 0)
        support_tickets = client.get('support_tickets', 0)
        end_date = client.get('end_date')

        # 1. Service Tier Upgrade Opportunities
        if satisfaction >= 4.0:
            if current_tier == 'Basic':
                opportunity_score += 35
                reasons.append("High satisfaction - strong candidate for upgrade from Basic to Standard tier")
                potential_revenue_increase += monthly_revenue * 0.4  # 40% increase

            elif current_tier == 'Standard':
                opportunity_score += 25
                reasons.append("High satisfaction - good candidate for upgrade from Standard to Premium")
                potential_revenue_increase += monthly_revenue * 0.5  # 50% increase

            elif current_tier == 'Premium':
                opportunity_score += 15
                reasons.append("High satisfaction - consider upgrade from Premium to Enterprise")
                potential_revenue_increase += monthly_revenue * 0.6  # 60% increase

        # 2. Support-based Opportunities
        if support_tickets > 15:
            opportunity_score += 20
            reasons.append(f"High support volume ({support_tickets} tickets) - offer enhanced support package")
            potential_revenue_increase += monthly_revenue * 0.15  # 15% for enhanced support

        elif support_tickets > 8:
            opportunity_score += 10
            reasons.append(f"Moderate support volume ({support_tickets} tickets) - consider premium support")
            potential_revenue_increase += monthly_revenue * 0.10

        # 3. Revenue-based Opportunities (low revenue but high satisfaction)
        if monthly_revenue < 2000 and satisfaction >= 4.0:
            opportunity_score += 25
            reasons.append("Low revenue but high satisfaction - significant growth potential")
            potential_revenue_increase += 1000  # Flat $1000 potential

        # 4. Contract Renewal Opportunities
        if end_date:
            try:
                end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
                days_until_end = (end_date_obj - datetime.now()).days

                if 0 <= days_until_end <= 30:
                    opportunity_score += 30
                    reasons.append(f"Contract expires in {days_until_end} days - urgent renewal opportunity")
                    potential_revenue_increase += monthly_revenue * 0.10  # 10% for contract extension

                elif 31 <= days_until_end <= 90:
                    opportunity_score += 20
                    reasons.append(f"Contract expires in {days_until_end} days - upcoming renewal")
                    potential_revenue_increase += monthly_revenue * 0.05

            except ValueError:
                # Handle invalid date format
                pass

        # 5. Additional Service Opportunities
        if satisfaction >= 4.5:
            opportunity_score += 15
            reasons.append("Exceptional satisfaction - ideal for additional services or referrals")
            potential_revenue_increase += monthly_revenue * 0.20

        # Only include meaningful opportunities (score >= 25)
        if opportunity_score >= 25 and reasons:
            # Determine opportunity type
            if any('upgrade' in reason.lower() for reason in reasons):
                opportunity_type = 'Upsell'
            elif any('renewal' in reason.lower() for reason in reasons):
                opportunity_type = 'Renewal'
            else:
                opportunity_type = 'Cross-sell'

            # Determine priority
            if opportunity_score >= 50:
                priority = 'High'
            elif opportunity_score >= 35:
                priority = 'Medium'
            else:
                priority = 'Low'

            opportunities.append({
                'client_name': client.get('name', 'Unknown'),
                'current_tier': current_tier,
                'monthly_revenue': monthly_revenue,
                'satisfaction_score': satisfaction,
                'support_tickets': support_tickets,
                'opportunity_score': opportunity_score,
                'opportunity_type': opportunity_type,
                'potential_revenue_increase': potential_revenue_increase,
                'reasons': reasons,
                'priority': priority,
                'account_manager': client.get('account_manager', 'Not Assigned'),
                'contract_end_date': end_date
            })

    # Sort by opportunity score (highest first)
    opportunities.sort(key=lambda x: x['opportunity_score'], reverse=True)

    # Calculate summary statistics
    total_potential_revenue = sum(o['potential_revenue_increase'] for o in opportunities)

    summary = {
        'total_opportunities': len(opportunities),
        'high_priority_opportunities': len([o for o in opportunities if o['priority'] == 'High']),
        'medium_priority_opportunities': len([o for o in opportunities if o['priority'] == 'Medium']),
        'low_priority_opportunities': len([o for o in opportunities if o['priority'] == 'Low']),
        'total_potential_revenue': total_potential_revenue,
        'opportunities_by_type': {},
        'generated_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }

    # Count opportunities by type
    for opp in opportunities:
        opp_type = opp['opportunity_type']
        summary['opportunities_by_type'][opp_type] = summary['opportunities_by_type'].get(opp_type, 0) + 1

    return jsonify({
        'report_type': 'sales_opportunity',
        'summary': summary,
        'data': opportunities,
        'total_records': len(opportunities)
    })


def generate_it_optimization_report():
    """Generate IT budget optimization report with concrete recommendations"""
    software_assets = db.get_software_assets()
    clients = db.get_clients()

    optimization_opportunities = []
    total_potential_savings = 0

    # 1. Software License Optimization
    for asset in software_assets:
        licenses = asset.get('licenses', 1)  # Avoid division by zero
        active_users = asset.get('active_users', 0)
        monthly_cost = asset.get('monthly_cost', 0)

        if licenses > 0:
            utilization = (active_users / licenses) * 100

            # Identify underutilized software
            if utilization < 70:
                unused_licenses = licenses - active_users
                cost_per_license = monthly_cost / licenses
                potential_savings = unused_licenses * cost_per_license * 0.8  # 80% recoverable

                optimization_opportunities.append({
                    'category': 'Software License Optimization',
                    'item_name': asset.get('name', 'Unknown'),
                    'vendor': asset.get('vendor', 'Unknown'),
                    'department': asset.get('department', 'Unknown'),
                    'current_state': f"{utilization:.1f}% utilization ({active_users}/{licenses} licenses)",
                    'recommendation': f"Reduce licenses from {licenses} to {active_users + 2} (maintaining 2 license buffer)",
                    'potential_savings': potential_savings,
                    'implementation_effort': 'Low',
                    'timeline': 'Immediate',
                    'confidence': 'High',
                    'impact': 'Cost Reduction'
                })
                total_potential_savings += potential_savings

            # Identify overutilized software (need more licenses)
            elif utilization > 95:
                optimization_opportunities.append({
                    'category': 'License Capacity Planning',
                    'item_name': asset.get('name', 'Unknown'),
                    'vendor': asset.get('vendor', 'Unknown'),
                    'department': asset.get('department', 'Unknown'),
                    'current_state': f"{utilization:.1f}% utilization - at capacity",
                    'recommendation': f"Consider adding 2-3 licenses to handle growth",
                    'potential_savings': -monthly_cost * 0.1,  # Negative savings = cost, but prevents issues
                    'implementation_effort': 'Low',
                    'timeline': '30 days',
                    'confidence': 'Medium',
                    'impact': 'Risk Mitigation'
                })

    # 2. Contract and Renewal Optimization
    for asset in software_assets:
        renewal_date = asset.get('renewal_date')
        monthly_cost = asset.get('monthly_cost', 0)

        if renewal_date:
            try:
                renewal_date_obj = datetime.strptime(renewal_date, '%Y-%m-%d')
                days_until_renewal = (renewal_date_obj - datetime.now()).days

                if 0 < days_until_renewal <= 60:
                    # Negotiation opportunity
                    potential_savings = monthly_cost * 0.15  # 15% potential discount

                    optimization_opportunities.append({
                        'category': 'Contract Renewal Negotiation',
                        'item_name': asset.get('name', 'Unknown'),
                        'vendor': asset.get('vendor', 'Unknown'),
                        'department': asset.get('department', 'Unknown'),
                        'current_state': f"Renewal in {days_until_renewal} days",
                        'recommendation': "Negotiate multi-year contract or volume discount",
                        'potential_savings': potential_savings,
                        'implementation_effort': 'Medium',
                        'timeline': f"{days_until_renewal} days",
                        'confidence': 'Medium',
                        'impact': 'Cost Reduction'
                    })
                    total_potential_savings += potential_savings

            except ValueError:
                # Skip invalid dates
                pass

    # 3. Duplicate Software Identification (simplified)
    software_by_category = {}
    for asset in software_assets:
        category = asset.get('category', 'Unknown')
        if category not in software_by_category:
            software_by_category[category] = []
        software_by_category[category].append(asset)

    for category, assets in software_by_category.items():
        if len(assets) > 1:
            total_category_cost = sum(a.get('monthly_cost', 0) for a in assets)
            potential_savings = total_category_cost * 0.20  # 20% savings through consolidation

            optimization_opportunities.append({
                'category': 'Software Consolidation',
                'item_name': f"Multiple {category} tools",
                'vendor': 'Various',
                'department': 'Multiple',
                'current_state': f"{len(assets)} different {category} tools in use",
                'recommendation': f"Consolidate to 1-2 enterprise tools for {category}",
                'potential_savings': potential_savings,
                'implementation_effort': 'High',
                'timeline': '90 days',
                'confidence': 'Medium',
                'impact': 'Cost Reduction & Efficiency'
            })
            total_potential_savings += potential_savings

    # 4. Service Delivery Optimization
    high_support_clients = [c for c in clients if c.get('support_tickets', 0) > 10 and c.get('status') == 'Active']
    for client in high_support_clients:
        client_revenue = client.get('monthly_revenue', 0)

        optimization_opportunities.append({
            'category': 'Service Delivery Optimization',
            'item_name': client.get('name', 'Unknown'),
            'vendor': 'N/A',
            'department': 'Service Delivery',
            'current_state': f"High support volume: {client.get('support_tickets', 0)} tickets/month",
            'recommendation': "Implement proactive monitoring and client training program",
            'potential_savings': client_revenue * 0.10,  # 10% revenue protection
            'implementation_effort': 'Medium',
            'timeline': '60 days',
            'confidence': 'High',
            'impact': 'Revenue Protection & Efficiency'
        })
        total_potential_savings += client_revenue * 0.10

    # 5. Cloud Cost Optimization Opportunities
    cloud_assets = [a for a in software_assets if any(cloud_term in a.get('name', '').lower()
                                                      for cloud_term in ['aws', 'azure', 'google cloud', 'cloud'])]

    for asset in cloud_assets:
        monthly_cost = asset.get('monthly_cost', 0)
        potential_savings = monthly_cost * 0.25  # 25% cloud optimization potential

        optimization_opportunities.append({
            'category': 'Cloud Cost Optimization',
            'item_name': asset.get('name', 'Unknown'),
            'vendor': asset.get('vendor', 'Unknown'),
            'department': asset.get('department', 'Unknown'),
            'current_state': f"Cloud service costing ${monthly_cost:.2f}/month",
            'recommendation': "Review reserved instances, spot instances, and right-sizing",
            'potential_savings': potential_savings,
            'implementation_effort': 'Medium',
            'timeline': '45 days',
            'confidence': 'High',
            'impact': 'Cost Reduction'
        })
        total_potential_savings += potential_savings

    # Sort by potential savings (highest first)
    optimization_opportunities.sort(key=lambda x: x['potential_savings'], reverse=True)

    # Calculate summary statistics
    opportunities_by_category = {}
    for opportunity in optimization_opportunities:
        category = opportunity['category']
        opportunities_by_category[category] = opportunities_by_category.get(category, 0) + 1

    summary = {
        'total_optimization_opportunities': len(optimization_opportunities),
        'total_potential_savings': total_potential_savings,
        'high_confidence_opportunities': len([o for o in optimization_opportunities if o['confidence'] == 'High']),
        'immediate_opportunities': len([o for o in optimization_opportunities if o['timeline'] == 'Immediate']),
        'opportunities_by_category': opportunities_by_category,
        'generated_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }

    return jsonify({
        'report_type': 'it_optimization',
        'summary': summary,
        'data': optimization_opportunities,
        'total_records': len(optimization_opportunities)
    })

# ===== EXPORT FUNCTIONS =====

def export_report_csv(report_type):
    """Export report as CSV"""
    # Generate the report data
    if report_type == 'client-performance':
        report_response = generate_client_performance_report()
    elif report_type == 'financial-summary':
        report_response = generate_financial_summary_report()
    elif report_type == 'software-utilization':
        report_response = generate_software_utilization_report()
    elif report_type == 'sales-opportunity':
        report_response = generate_sales_opportunity_report()
    elif report_type == 'it-optimization':
        report_response = generate_it_optimization_report()
    else:
        return jsonify({'error': 'Invalid report type'}), 400

    report_data = report_response.get_json()

    # Create CSV output
    output = io.StringIO()
    writer = csv.writer(output)

    if report_type == 'client-performance':
        writer.writerow(['Client Name', 'Industry', 'Service Tier', 'Status', 'Monthly Revenue',
                         'Contract Value', 'Support Tickets', 'Satisfaction Score', 'Monthly Profit',
                         'Profit Margin', 'Health Score', 'Health Status', 'Account Manager'])

        for item in report_data['data']:
            writer.writerow([
                item['client_name'],
                item['industry'],
                item['service_tier'],
                item['status'],
                item['monthly_revenue'],
                item['contract_value'],
                item['support_tickets'],
                item['satisfaction_score'],
                item['monthly_profit'],
                item['profit_margin'],
                item['health_score'],
                item['health_status'],
                item['account_manager']
            ])

    elif report_type == 'software-utilization':
        writer.writerow(['Software Name', 'Vendor', 'Category', 'Department', 'Monthly Cost',
                         'Total Licenses', 'Active Users', 'Utilization Rate', 'Unused Licenses',
                         'Monthly Waste', 'Potential Savings', 'Optimization Priority', 'Renewal Date',
                         'Renewal Alert'])

        for item in report_data['data']:
            writer.writerow([
                item['software_name'],
                item['vendor'],
                item['category'],
                item['department'],
                item['monthly_cost'],
                item['total_licenses'],
                item['active_users'],
                item['utilization_rate'],
                item['unused_licenses'],
                item['monthly_waste'],
                item['potential_savings'],
                item['optimization_priority'],
                item['renewal_date'],
                item['renewal_alert']
            ])

    # Add other report types as needed...

    output.seek(0)

    # Log the export
    db.log_audit(
        current_user.id,
        'EXPORT',
        'reports',
        None,
        {'report_type': report_type, 'format': 'csv'}
    )

    filename = f"{report_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename
    )


def export_report_excel(report_type):
    """Export report as Excel - placeholder for future implementation"""
    flash('Excel export coming soon! Using CSV for now.', 'info')
    return export_report_csv(report_type)


def get_health_status(score):
    """Get health status based on score"""
    if score >= 80:
        return 'Excellent'
    elif score >= 60:
        return 'Good'
    elif score >= 40:
        return 'Fair'
    else:
        return 'Poor'


def calculate_overall_utilization(software_assets):
    """Calculate overall software utilization rate"""
    total_licenses = sum(asset['licenses'] for asset in software_assets)
    total_active_users = sum(asset['active_users'] for asset in software_assets)
    return (total_active_users / total_licenses * 100) if total_licenses > 0 else 0


@app.route('/profile')
@login_required
def profile():
    """User profile page"""
    return render_template('profile.html', user=current_user)


# Utility Functions
def calculate_client_health(satisfaction, tickets, profit):
    """Calculate overall client health score"""
    satisfaction_score = satisfaction * 20  # 0-100 scale
    ticket_penalty = min(tickets * 2, 30)  # Penalty for high ticket volume
    profit_bonus = min(profit / 1000, 20)  # Bonus for high profit clients

    health = satisfaction_score - ticket_penalty + profit_bonus
    return max(0, min(100, health))


def calculate_optimization_score(utilization_rate, waste_cost):
    """Calculate software optimization score"""
    util_score = min(utilization_rate, 100)
    waste_penalty = min(waste_cost / 100, 50)  # Penalty for waste

    return max(0, min(100, util_score - waste_penalty))


# Error Handlers
@app.errorhandler(404)
def not_found_error(error):
    app.logger.error(f'404 Error: {error}')
    return render_template('404.html'), 404


@app.errorhandler(500)
def internal_error(error):
    app.logger.error(f'500 Error: {error}')
    return render_template('500.html'), 500


@app.errorhandler(403)
def forbidden_error(error):
    app.logger.error(f'403 Error: {error}')
    return render_template('403.html'), 403


@app.errorhandler(401)
def unauthorized_error(error):
    app.logger.error(f'401 Error: {error}')
    return render_template('401.html'), 401


# Add this function before the template creation
@app.template_filter('days_until')
def days_until_filter(renewal_date):
    if not renewal_date:
        return None
    try:
        renewal_date_obj = datetime.strptime(str(renewal_date), '%Y-%m-%d')
        return (renewal_date_obj - datetime.now()).days
    except (ValueError, TypeError):
        return None


@app.template_filter('days_until')
def days_until_filter(renewal_date):
    if not renewal_date:
        return None
    try:
        if isinstance(renewal_date, str):
            renewal_date_obj = datetime.strptime(renewal_date, '%Y-%m-%d')
        else:
            renewal_date_obj = renewal_date
        return (renewal_date_obj - datetime.now()).days
    except (ValueError, TypeError):
        return None


# Create templates directory and files
if not os.path.exists('templates'):
    os.makedirs('templates')

# HTML Templates
templates = {
    'base.html': '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MSP Business Intelligence</title>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/3.9.1/chart.min.js"></script>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.10.0/font/bootstrap-icons.css">
    <style>
        :root {
            --primary: #667eea;
            --secondary: #764ba2;
            --success: #28a745;
            --danger: #dc3545;
            --warning: #ffc107;
            --info: #17a2b8;
            --light: #f8f9fa;
            --dark: #343a40;
        }

        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background-color: #f5f8fa;
            color: #333;
        }

        .navbar {
            background: linear-gradient(135deg, var(--primary) 0%, var(--secondary) 100%);
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }

        .sidebar {
            background-color: #2c3e50;
            color: white;
            min-height: calc(100vh - 56px);
            padding: 0;
        }

        .sidebar .nav-link {
            color: rgba(255, 255, 255, 0.8);
            padding: 1rem 1.5rem;
            border-left: 3px solid transparent;
        }

        .sidebar .nav-link:hover,
        .sidebar .nav-link.active {
            color: white;
            background-color: rgba(255, 255, 255, 0.1);
            border-left-color: var(--primary);
        }

        .sidebar .nav-link i {
            margin-right: 0.5rem;
            width: 20px;
        }

        .card {
            border: none;
            border-radius: 10px;
            box-shadow: 0 2px 15px rgba(0, 0, 0, 0.08);
            transition: transform 0.3s, box-shadow 0.3s;
            margin-bottom: 1.5rem;
        }

        .card:hover {
            transform: translateY(-5px);
            box-shadow: 0 5px 20px rgba(0, 0, 0, 0.12);
        }

        .card-header {
            background: white;
            border-bottom: 1px solid #eee;
            font-weight: 600;
            color: var(--primary);
        }

        .stat-card {
            text-align: center;
            padding: 1.5rem;
        }

        .stat-number {
            font-size: 2.2rem;
            font-weight: bold;
            color: var(--primary);
            margin-bottom: 0.5rem;
        }

        .stat-label {
            color: #6c757d;
            font-size: 0.9rem;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }

        .chart-container {
            position: relative;
            height: 350px;
            margin-top: 1rem;
        }

        .health-score {
            display: inline-block;
            padding: 0.3rem 0.8rem;
            border-radius: 20px;
            color: white;
            font-weight: bold;
            font-size: 0.85rem;
        }

        .health-excellent { background: var(--success); }
        .health-good { background: var(--info); }
        .health-fair { background: var(--warning); color: #333; }
        .health-poor { background: var(--danger); }

        .btn-primary {
            background: linear-gradient(135deg, var(--primary) 0%, var(--secondary) 100%);
            border: none;
        }

        .btn-primary:hover {
            background: linear-gradient(135deg, #5a6fd8 0%, #6a4190 100%);
        }

        .table th {
            border-top: none;
            font-weight: 600;
            color: #495057;
            background-color: #f8f9fa;
        }

        .filter-bar {
            background: white;
            padding: 1rem;
            border-radius: 8px;
            margin-bottom: 1.5rem;
            box-shadow: 0 2px 10px rgba(0,0,0,0.05);
        }

        .alert-flash {
            position: fixed;
            top: 80px;
            right: 20px;
            z-index: 1050;
            min-width: 300px;
            animation: slideIn 0.3s ease-out;
        }

        @keyframes slideIn {
            from { transform: translateX(100%); opacity: 0; }
            to { transform: translateX(0); opacity: 1; }
        }

        /* Responsive adjustments */
        @media (max-width: 768px) {
            .sidebar {
                min-height: auto;
            }

            .stat-number {
                font-size: 1.8rem;
            }

            .chart-container {
                height: 300px;
            }
        }
    </style>
</head>
<body>
    <nav class="navbar navbar-expand-lg navbar-dark">
        <div class="container-fluid">
            <a class="navbar-brand" href="/">
                <i class="bi bi-graph-up"></i> MSP Intelligence
            </a>

            <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#navbarNav">
                <span class="navbar-toggler-icon"></span>
            </button>

            <div class="collapse navbar-collapse" id="navbarNav">
                <ul class="navbar-nav ms-auto">
                    <li class="nav-item dropdown">
                        <a class="nav-link dropdown-toggle" href="#" role="button" data-bs-toggle="dropdown">
                            <i class="bi bi-person-circle"></i> {{ current_user.username }}
                        </a>
                        <ul class="dropdown-menu dropdown-menu-end">
                            <li><a class="dropdown-item" href="{{ url_for('profile') }}">Profile</a></li>
                            <li><hr class="dropdown-divider"></li>
                            <li><a class="dropdown-item" href="{{ url_for('logout') }}">Logout</a></li>
                        </ul>
                    </li>
                </ul>
            </div>
        </div>
    </nav>

    <div class="container-fluid">
        <div class="row">
            <!-- Sidebar -->
            <div class="col-lg-2 col-md-3 d-md-block sidebar collapse">
                <div class="pt-3">
                    <ul class="nav flex-column">
                        <li class="nav-item">
                            <a class="nav-link {{ 'active' if request.endpoint == 'dashboard' }}" href="{{ url_for('dashboard') }}">
                                <i class="bi bi-speedometer2"></i> Dashboard
                            </a>
                        </li>
                        <li class="nav-item">
                            <a class="nav-link {{ 'active' if request.endpoint == 'clients_page' }}" href="{{ url_for('clients_page') }}">
                                <i class="bi bi-people"></i> Clients
                            </a>
                        </li>
                        <li class="nav-item">
                            <a class="nav-link {{ 'active' if request.endpoint == 'software_page' }}" href="{{ url_for('software_page') }}">
                                <i class="bi bi-cpu"></i> Software Assets
                            </a>
                        </li>
                        <li class="nav-item">
                            <a class="nav-link {{ 'active' if request.endpoint == 'reports_page' }}" href="{{ url_for('reports_page') }}">
                                <i class="bi bi-bar-chart"></i> Reports
                            </a>
                        </li>
                        {% if current_user.role == 'admin' %}
                        <li class="nav-item">
                            <a class="nav-link {{ 'active' if request.endpoint == 'admin_dashboard' }}" href="#">
                                <i class="bi bi-shield-lock"></i> Admin
                            </a>
                        </li>
                        {% endif %}
                    </ul>
                </div>
            </div>

            <!-- Main content -->
            <main class="col-lg-10 col-md-9 ms-sm-auto px-md-4 py-4">
                <!-- Flash messages -->
                {% with messages = get_flashed_messages(with_categories=true) %}
                    {% if messages %}
                        {% for category, message in messages %}
                            <div class="alert alert-{{ category }} alert-dismissible fade show alert-flash" role="alert">
                                {{ message }}
                                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
                            </div>
                        {% endfor %}
                    {% endif %}
                {% endwith %}

                {% block content %}{% endblock %}
            </main>
        </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
    <script>
        // Auto-dismiss alerts after 5 seconds
        setTimeout(() => {
            const alerts = document.querySelectorAll('.alert');
            alerts.forEach(alert => {
                new bootstrap.Alert(alert).close();
            });
        }, 5000);

        // Enable tooltips
        const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
        tooltipTriggerList.map(function (tooltipTriggerEl) {
            return new bootstrap.Tooltip(tooltipTriggerEl);
        });
    </script>
    {% block scripts %}{% endblock %}
</body>
</html>''',

    'login.html': '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Login - MSP Intelligence</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.10.0/font/bootstrap-icons.css">
    <style>
        body {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            height: 100vh;
            display: flex;
            align-items: center;
        }

        .login-card {
            background: white;
            border-radius: 15px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.2);
            padding: 2rem;
        }

        .logo {
            text-align: center;
            margin-bottom: 2rem;
            color: #667eea;
            font-weight: bold;
            font-size: 2rem;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="row justify-content-center">
            <div class="col-md-6 col-lg-4">
                <div class="login-card">
                    <div class="logo">
                        <i class="bi bi-graph-up"></i> MSP Intelligence
                    </div>

                    {% with messages = get_flashed_messages(with_categories=true) %}
                        {% if messages %}
                            {% for category, message in messages %}
                                <div class="alert alert-{{ category }} alert-dismissible fade show" role="alert">
                                    {{ message }}
                                    <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
                                </div>
                            {% endfor %}
                        {% endif %}
                    {% endwith %}

                    <form method="POST" action="{{ url_for('login') }}">
                        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">

                        <div class="mb-3">
                            <label for="username" class="form-label">Username</label>
                            <input type="text" class="form-control" id="username" name="username" required>
                        </div>

                        <div class="mb-3">
                            <label for="password" class="form-label">Password</label>
                            <input type="password" class="form-control" id="password" name="password" required>
                        </div>

                        <div class="mb-3 form-check">
                            <input type="checkbox" class="form-check-input" id="remember" name="remember">
                            <label class="form-check-label" for="remember">Remember me</label>
                        </div>

                        <button type="submit" class="btn btn-primary w-100">Login</button>
                    </form>

                    <hr>

                    <div class="text-center">
                        <a href="{{ url_for('register') }}">Create an account</a>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>''',

    'register.html': '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Register - MSP Intelligence</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.10.0/font/bootstrap-icons.css">
    <style>
        body {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            height: 100vh;
            display: flex;
            align-items: center;
        }

        .register-card {
            background: white;
            border-radius: 15px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.2);
            padding: 2rem;
        }

        .logo {
            text-align: center;
            margin-bottom: 2rem;
            color: #667eea;
            font-weight: bold;
            font-size: 2rem;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="row justify-content-center">
            <div class="col-md-6 col-lg-4">
                <div class="register-card">
                    <div class="logo">
                        <i class="bi bi-graph-up"></i> MSP Intelligence
                    </div>

                    {% with messages = get_flashed_messages(with_categories=true) %}
                        {% if messages %}
                            {% for category, message in messages %}
                                <div class="alert alert-{{ category }} alert-dismissible fade show" role="alert">
                                    {{ message }}
                                    <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
                                </div>
                            {% endfor %}
                        {% endif %}
                    {% endwith %}

                    <form method="POST" action="{{ url_for('register') }}">
                        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">

                        <div class="mb-3">
                            <label for="username" class="form-label">Username</label>
                            <input type="text" class="form-control" id="username" name="username" required>
                        </div>

                        <div class="mb-3">
                            <label for="email" class="form-label">Email</label>
                            <input type="email" class="form-control" id="email" name="email" required>
                        </div>

                        <div class="mb-3">
                            <label for="password" class="form-label">Password</label>
                            <input type="password" class="form-control" id="password" name="password" required>
                        </div>

                        <div class="mb-3">
                            <label for="confirm_password" class="form-label">Confirm Password</label>
                            <input type="password" class="form-control" id="confirm_password" name="confirm_password" required>
                        </div>

                        <button type="submit" class="btn btn-primary w-100">Register</button>
                    </form>

                    <hr>

                    <div class="text-center">
                        <a href="{{ url_for('login') }}">Already have an account? Login</a>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
</body>
</html>''',

    'dashboard.html': '''{% extends "base.html" %}
    # In dashboard.html - add this at the beginning of the content block
{% if not has_data %}
<div class="row">
    <div class="col-12">
        <div class="card">
            <div class="card-body text-center py-5">
                <i class="bi bi-graph-up display-1 text-primary mb-3"></i>
                <h2>Welcome to MSP Intelligence</h2>
                <p class="lead text-muted mb-4">Get started by adding your first client or software asset to begin tracking your MSP performance.</p>
                <div class="d-flex justify-content-center gap-3">
                    <a href="{{ url_for('add_client') }}" class="btn btn-primary btn-lg">
                        <i class="bi bi-people"></i> Add First Client
                    </a>
                    <a href="{{ url_for('add_software') }}" class="btn btn-outline-primary btn-lg">
                        <i class="bi bi-cpu"></i> Add First Software
                    </a>
                </div>
            </div>
        </div>
    </div>
</div>
{% else %}
<!-- Existing dashboard content here -->
{% endif %}


{% block content %}
<div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pb-3 mb-3 border-bottom">
    <h1 class="h2">Dashboard</h1>
    <div class="btn-toolbar mb-2 mb-md-0">
        <div class="btn-group me-2">
            <button type="button" class="btn btn-sm btn-outline-secondary">Share</button>
            <button type="button" class="btn btn-sm btn-outline-secondary">Export</button>
        </div>
        <button type="button" class="btn btn-sm btn-outline-secondary dropdown-toggle">
            <i class="bi bi-calendar"></i> This week
        </button>
    </div>
</div>

<div class="row">
    <div class="col-md-3">
        <div class="card stat-card">
            <div class="stat-number" id="total-revenue">$0</div>
            <div class="stat-label">Monthly Revenue</div>
        </div>
    </div>
    <div class="col-md-3">
        <div class="card stat-card">
            <div class="stat-number" id="active-clients">0</div>
            <div class="stat-label">Active Clients</div>
        </div>
    </div>
    <div class="col-md-3">
        <div class="card stat-card">
            <div class="stat-number" id="avg-profit-margin">0%</div>
            <div class="stat-label">Avg Profit Margin</div>
        </div>
    </div>
    <div class="col-md-3">
        <div class="card stat-card">
            <div class="stat-number" id="software-waste">$0</div>
            <div class="stat-label">Software Waste/Month</div>
        </div>
    </div>
</div>

<div class="row mt-4">
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="card-title mb-0">Revenue Trends</h5>
            </div>
            <div class="card-body">
                <div class="chart-container">
                    <canvas id="revenueChart"></canvas>
                </div>
            </div>
        </div>
    </div>
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h5 class="card-title mb-0">Department Spending</h5>
            </div>
            <div class="card-body">
                <div class="chart-container">
                    <canvas id="departmentChart"></canvas>
                </div>
            </div>
        </div>
    </div>
</div>

<div class="row mt-4">
    <div class="col-12">
        <div class="card">
            <div class="card-header">
                <h5 class="card-title mb-0">Top Clients by Profitability</h5>
            </div>
            <div class="card-body">
                <div class="table-responsive">
                    <table class="table table-hover" id="clients-table">
                        <thead>
                            <tr>
                                <th>Client</th>
                                <th>Monthly Revenue</th>
                                <th>Profit</th>
                                <th>Margin</th>
                                <th>Health Score</th>
                                <th>Satisfaction</th>
                            </tr>
                        </thead>
                        <tbody></tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>
</div>
{% endblock %}

{% block scripts %}
<script>
document.addEventListener('DOMContentLoaded', function() {
    loadDashboardData();
    loadRevenueChart();
    loadDepartmentChart();
});

async function loadDashboardData() {
    try {
        const response = await fetch('/api/client-profitability');
        const clients = await response.json();

        // Calculate summary stats
        const totalRevenue = clients.reduce((sum, c) => sum + c.revenue, 0);
        const activeClients = clients.length;
        const avgMargin = clients.reduce((sum, c) => sum + c.profit_margin, 0) / clients.length;

        document.getElementById('total-revenue').textContent = 
            '$' + totalRevenue.toLocaleString();
        document.getElementById('active-clients').textContent = activeClients;
        document.getElementById('avg-profit-margin').textContent = 
            (avgMargin * 100).toFixed(1) + '%';

        // Load software waste
        const softwareResponse = await fetch('/api/software-optimization');
        const software = await softwareResponse.json();
        const totalWaste = software.reduce((sum, s) => sum + s.waste_cost, 0);
        document.getElementById('software-waste').textContent = 
            '$' + Math.round(totalWaste).toLocaleString();

        // Populate clients table
        const tbody = document.querySelector('#clients-table tbody');
        clients.sort((a, b) => b.profit - a.profit).slice(0, 10).forEach(client => {
            const row = tbody.insertRow();
            row.innerHTML = `
                <td>${client.name}</td>
                <td>$${client.revenue.toLocaleString()}</td>
                <td>$${Math.round(client.profit).toLocaleString()}</td>
                <td>${(client.profit_margin * 100).toFixed(1)}%</td>
                <td><span class="health-score ${getHealthClass(client.health_score)}">${Math.round(client.health_score)}</span></td>
                <td>${client.satisfaction}/5</td>
            `;
        });

    } catch (error) {
        console.error('Error loading dashboard data:', error);
    }
}

async function loadRevenueChart() {
    try {
        const response = await fetch('/api/revenue-trends');
        const data = await response.json();

        const ctx = document.getElementById('revenueChart').getContext('2d');
        new Chart(ctx, {
            type: 'line',
            data: {
                labels: data.months,
                datasets: [{
                    label: 'Monthly Revenue',
                    data: data.revenues,
                    borderColor: '#667eea',
                    backgroundColor: 'rgba(102, 126, 234, 0.1)',
                    fill: true,
                    tension: 0.4
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: false
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: function(value) {
                                return '$' + value.toLocaleString();
                            }
                        }
                    }
                }
            }
        });
    } catch (error) {
        console.error('Error loading revenue chart:', error);
    }
}

async function loadDepartmentChart() {
    try {
        const response = await fetch('/api/department-spend');
        const data = await response.json();

        const ctx = document.getElementById('departmentChart').getContext('2d');
        new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: data.map(d => d.department),
                datasets: [{
                    data: data.map(d => d.total_spend),
                    backgroundColor: [
                        '#667eea', '#764ba2', '#f093fb', '#f5576c',
                        '#4ecdc4', '#45b7d1', '#96ceb4', '#feca57'
                    ]
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom'
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return context.label + ': $' + context.raw.toLocaleString();
                            }
                        }
                    }
                }
            }
        });
    } catch (error) {
        console.error('Error loading department chart:', error);
    }
}

function getHealthClass(score) {
    if (score >= 80) return 'health-excellent';
    if (score >= 60) return 'health-good';
    if (score >= 40) return 'health-fair';
    return 'health-poor';
}
</script>
{% endblock %}
''',

    # Update the clients.html template to use dictionary access:

    'clients.html': '''{% extends "base.html" %}

{% if not has_clients %}
{% include 'empty_clients.html' %}
{% else %}
<!-- Existing clients table content -->
{% endif %}


{% block content %}
<div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pb-3 mb-3 border-bottom">
    <h1 class="h2">Client Management</h1>
    <div class="btn-toolbar mb-2 mb-md-0">
        <a href="{{ url_for('add_client') }}" class="btn btn-primary me-2">
            <i class="bi bi-plus-circle"></i> Add Client
        </a>
        <a href="{{ url_for('export_clients') }}" class="btn btn-outline-secondary">
            <i class="bi bi-download"></i> Export
        </a>
    </div>
</div>

<div class="filter-bar">
    <form method="GET" class="row g-3">
        <div class="col-md-3">
            <label for="status" class="form-label">Status</label>
            <select class="form-select" id="status" name="status">
                <option value="">All Statuses</option>
                <option value="Active" {{ 'selected' if filters.get('status') == 'Active' }}>Active</option>
                <option value="Inactive" {{ 'selected' if filters.get('status') == 'Inactive' }}>Inactive</option>
                <option value="Churned" {{ 'selected' if filters.get('status') == 'Churned' }}>Churned</option>
            </select>
        </div>
        <div class="col-md-3">
            <label for="industry" class="form-label">Industry</label>
            <select class="form-select" id="industry" name="industry">
                <option value="">All Industries</option>
                <option value="Technology" {{ 'selected' if filters.get('industry') == 'Technology' }}>Technology</option>
                <option value="Healthcare" {{ 'selected' if filters.get('industry') == 'Healthcare' }}>Healthcare</option>
                <option value="Finance" {{ 'selected' if filters.get('industry') == 'Finance' }}>Finance</option>
                <option value="Retail" {{ 'selected' if filters.get('industry') == 'Retail' }}>Retail</option>
                <option value="Manufacturing" {{ 'selected' if filters.get('industry') == 'Manufacturing' }}>Manufacturing</option>
                <option value="Legal" {{ 'selected' if filters.get('industry') == 'Legal' }}>Legal</option>
                <option value="Education" {{ 'selected' if filters.get('industry') == 'Education' }}>Education</option>
                <option value="Construction" {{ 'selected' if filters.get('industry') == 'Construction' }}>Construction</option>
            </select>
        </div>
        <div class="col-md-3">
            <label for="service_tier" class="form-label">Service Tier</label>
            <select class="form-select" id="service_tier" name="service_tier">
                <option value="">All Tiers</option>
                <option value="Basic" {{ 'selected' if filters.get('service_tier') == 'Basic' }}>Basic</option>
                <option value="Standard" {{ 'selected' if filters.get('service_tier') == 'Standard' }}>Standard</option>
                <option value="Premium" {{ 'selected' if filters.get('service_tier') == 'Premium' }}>Premium</option>
                <option value="Enterprise" {{ 'selected' if filters.get('service_tier') == 'Enterprise' }}>Enterprise</option>
            </select>
        </div>
        <div class="col-md-3 align-self-end">
            <button type="submit" class="btn btn-primary w-100">Apply Filters</button>
        </div>
    </form>
</div>

<div class="card">
    <div class="card-body">
        <div class="table-responsive">
            <table class="table table-hover">
                <thead>
                    <tr>
                        <th>Name</th>
                        <th>Industry</th>
                        <th>Service Tier</th>
                        <th>Monthly Revenue</th>
                        <th>Status</th>
                        <th>Satisfaction</th>
                        <th>Actions</th>
                    </tr>
                </thead>
                <tbody>
                    {% for client in clients %}
                    <tr>
                        <td>{{ client.name }}</td>
                        <td>{{ client.industry }}</td>
                        <td><span class="badge bg-info">{{ client.service_tier }}</span></td>
                        <td>${{ "{:,.2f}".format(client.monthly_revenue) }}</td>
                        <td>
                            {% if client.status == 'Active' %}
                                <span class="badge bg-success">Active</span>
                            {% elif client.status == 'Inactive' %}
                                <span class="badge bg-warning">Inactive</span>
                            {% else %}
                                <span class="badge bg-danger">Churned</span>
                            {% endif %}
                        </td>

<td>
    <div class="d-flex align-items-center">
        <span class="me-2">{{ client.satisfaction_score }}/5</span>
        <div class="text-warning">
            {% for i in range(5) %}
                {% if i < client.satisfaction_score %}
                    ★
                {% else %}
                    ☆
                {% endif %}
            {% endfor %}
        </div>
    </div>
</td>

                        <td>
                            <div class="btn-group">
                                <a href="{{ url_for('edit_client', client_id=client.id) }}" class="btn btn-sm btn-outline-primary">
                                    <i class="bi bi-pencil"></i>
                                </a>
                                <form method="POST" action="{{ url_for('delete_client', client_id=client.id) }}" class="d-inline">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                                    <button type="submit" class="btn btn-sm btn-outline-danger" onclick="return confirm('Are you sure you want to delete this client?')">
                                        <i class="bi bi-trash"></i>
                                    </button>
                                </form>
                            </div>
                        </td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
</div>
{% endblock %}
''',

    # Replace the client_form.html template in your templates dictionary with this corrected version:

    'client_form.html': '''{% extends "base.html" %}

    {% block content %}
    <div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pb-3 mb-3 border-bottom">
        <h1 class="h2">{{ action }} Client</h1>
        <div class="btn-toolbar mb-2 mb-md-0">
            <a href="{{ url_for('clients_page') }}" class="btn btn-outline-secondary">
                <i class="bi bi-arrow-left"></i> Back to Clients
            </a>
        </div>
    </div>

    <div class="card">
        <div class="card-body">
            <form method="POST">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">

                <div class="row">
                    <div class="col-md-6">
                        <div class="mb-3">
                            <label for="name" class="form-label">Client Name *</label>
                            <input type="text" class="form-control" id="name" name="name" 
                                   value="{{ client.name if client else '' }}" required>
                        </div>
                    </div>
                    <div class="col-md-6">
                        <div class="mb-3">
                            <label for="industry" class="form-label">Industry *</label>
                            <select class="form-select" id="industry" name="industry" required>
                                <option value="">Select Industry</option>
                                <option value="Technology" {{ 'selected' if client and client.industry == 'Technology' }}>Technology</option>
                                <option value="Healthcare" {{ 'selected' if client and client.industry == 'Healthcare' }}>Healthcare</option>
                                <option value="Finance" {{ 'selected' if client and client.industry == 'Finance' }}>Finance</option>
                                <option value="Retail" {{ 'selected' if client and client.industry == 'Retail' }}>Retail</option>
                                <option value="Manufacturing" {{ 'selected' if client and client.industry == 'Manufacturing' }}>Manufacturing</option>
                                <option value="Legal" {{ 'selected' if client and client.industry == 'Legal' }}>Legal</option>
                                <option value="Education" {{ 'selected' if client and client.industry == 'Education' }}>Education</option>
                                <option value="Construction" {{ 'selected' if client and client.industry == 'Construction' }}>Construction</option>
                            </select>
                        </div>
                    </div>
                </div>

                <div class="row">
                    <div class="col-md-4">
                        <div class="mb-3">
                            <label for="monthly_revenue" class="form-label">Monthly Revenue ($) *</label>
                            <input type="number" step="0.01" class="form-control" id="monthly_revenue" name="monthly_revenue" 
                                   value="{{ client.monthly_revenue if client else '' }}" required>
                        </div>
                    </div>
                    <div class="col-md-4">
                        <div class="mb-3">
                            <label for="contract_value" class="form-label">Contract Value ($) *</label>
                            <input type="number" step="0.01" class="form-control" id="contract_value" name="contract_value" 
                                   value="{{ client.contract_value if client else '' }}" required>
                        </div>
                    </div>
                    <div class="col-md-4">
                        <div class="mb-3">
                            <label for="service_tier" class="form-label">Service Tier *</label>
                            <select class="form-select" id="service_tier" name="service_tier" required>
                                <option value="">Select Tier</option>
                                <option value="Basic" {{ 'selected' if client and client.service_tier == 'Basic' }}>Basic</option>
                                <option value="Standard" {{ 'selected' if client and client.service_tier == 'Standard' }}>Standard</option>
                                <option value="Premium" {{ 'selected' if client and client.service_tier == 'Premium' }}>Premium</option>
                                <option value="Enterprise" {{ 'selected' if client and client.service_tier == 'Enterprise' }}>Enterprise</option>
                            </select>
                        </div>
                    </div>
                </div>

                <div class="row">
                    <div class="col-md-4">
                        <div class="mb-3">
                            <label for="start_date" class="form-label">Start Date *</label>
                            <input type="date" class="form-control" id="start_date" name="start_date" 
                                   value="{{ client.start_date if client else '' }}" required>
                        </div>
                    </div>
                    <div class="col-md-4">
                        <div class="mb-3">
                            <label for="end_date" class="form-label">End Date *</label>
                            <input type="date" class="form-control" id="end_date" name="end_date" 
                                   value="{{ client.end_date if client else '' }}" required>
                        </div>
                    </div>
                    <div class="col-md-4">
                        <div class="mb-3">
                            <label for="status" class="form-label">Status *</label>
                            <select class="form-select" id="status" name="status" required>
                                <option value="">Select Status</option>
                                <option value="Active" {{ 'selected' if client and client.status == 'Active' }}>Active</option>
                                <option value="Inactive" {{ 'selected' if client and client.status == 'Inactive' }}>Inactive</option>
                                <option value="Churned" {{ 'selected' if client and client.status == 'Churned' }}>Churned</option>
                            </select>
                        </div>
                    </div>
                </div>

                <div class="row">
                    <div class="col-md-4">
                        <div class="mb-3">
                            <label for="support_tickets" class="form-label">Support Tickets (Monthly)</label>
                            <input type="number" class="form-control" id="support_tickets" name="support_tickets" 
                                value="{{ client.support_tickets if client and client.support_tickets else '0' }}">
                        </div>
                    </div>
                    <div class="col-md-4">
                        <div class="mb-3">
                            <label for="satisfaction_score" class="form-label">Satisfaction Score (1-5)</label>
                            <input type="number" step="0.1" min="1" max="5" class="form-control" id="satisfaction_score" 
                                name="satisfaction_score" value="{{ client.satisfaction_score if client and client.satisfaction_score else '4.0' }}">
                        </div>
                    </div>
                    <div class="col-md-4">
                        <div class="mb-3">
                            <label for="account_manager" class="form-label">Account Manager</label>
                            <input type="text" class="form-control" id="account_manager" name="account_manager" 
                                   value="{{ client.account_manager if client else '' }}">
                        </div>
                    </div>
                </div>

                <div class="mb-3">
                    <label for="notes" class="form-label">Notes</label>
                    <textarea class="form-control" id="notes" name="notes" rows="3">{{ client.notes if client else '' }}</textarea>
                </div>

                <button type="submit" class="btn btn-primary">Save Client</button>
                <a href="{{ url_for('clients_page') }}" class="btn btn-secondary">Cancel</a>
            </form>
        </div>
    </div>
    {% endblock %}''',

    # Update the software.html template to use dictionary access:

    'software.html': '''{% extends "base.html" %}
{% if not has_software %}
{% include 'empty_software.html' %}
{% else %}
<!-- Existing software table content -->
{% endif %}

{% block content %}
<div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pb-3 mb-3 border-bottom">
    <h1 class="h2">Software Asset Management</h1>
    <div class="btn-toolbar mb-2 mb-md-0">
        <a href="{{ url_for('add_software') }}" class="btn btn-primary me-2">
            <i class="bi bi-plus-circle"></i> Add Software
        </a>
        <a href="{{ url_for('export_software') }}" class="btn btn-outline-secondary">
            <i class="bi bi-download"></i> Export
        </a>
    </div>
</div>

<div class="filter-bar">
    <form method="GET" class="row g-3">
        <div class="col-md-4">
            <label for="department" class="form-label">Department</label>
            <select class="form-select" id="department" name="department">
                <option value="">All Departments</option>
                <option value="IT" {{ 'selected' if filters.get('department') == 'IT' }}>IT</option>
                <option value="Marketing" {{ 'selected' if filters.get('department') == 'Marketing' }}>Marketing</option>
                <option value="Sales" {{ 'selected' if filters.get('department') == 'Sales' }}>Sales</option>
                <option value="HR" {{ 'selected' if filters.get('department') == 'HR' }}>HR</option>
                <option value="Development" {{ 'selected' if filters.get('department') == 'Development' }}>Development</option>
                <option value="Finance" {{ 'selected' if filters.get('department') == 'Finance' }}>Finance</option>
                <option value="Legal" {{ 'selected' if filters.get('department') == 'Legal' }}>Legal</option>
            </select>
        </div>
        <div class="col-md-4">
            <label for="category" class="form-label">Category</label>
            <select class="form-select" id="category" name="category">
                <option value="">All Categories</option>
                <option value="Productivity" {{ 'selected' if filters.get('category') == 'Productivity' }}>Productivity</option>
                <option value="Design" {{ 'selected' if filters.get('category') == 'Design' }}>Design</option>
                <option value="CRM" {{ 'selected' if filters.get('category') == 'CRM' }}>CRM</option>
                <option value="Communication" {{ 'selected' if filters.get('category') == 'Communication' }}>Communication</option>
                <option value="Project Management" {{ 'selected' if filters.get('category') == 'Project Management' }}>Project Management</option>
                <option value="Analytics" {{ 'selected' if filters.get('category') == 'Analytics' }}>Analytics</option>
                <option value="Document Management" {{ 'selected' if filters.get('category') == 'Document Management' }}>Document Management</option>
                <option value="Security" {{ 'selected' if filters.get('category') == 'Security' }}>Security</option>
                <option value="Data Protection" {{ 'selected' if filters.get('category') == 'Data Protection' }}>Data Protection</option>
            </select>
        </div>
        <div class="col-md-4 align-self-end">
            <button type="submit" class="btn btn-primary w-100">Apply Filters</button>
        </div>
    </form>
</div>

<div class="card">
    <div class="card-body">
        <div class="table-responsive">
            <table class="table table-hover">
                <thead>
                    <tr>
                        <th>Software</th>
                        <th>Vendor</th>
                        <th>Category</th>
                        <th>Monthly Cost</th>
                        <th>Utilization</th>
                        <th>Department</th>
                        <th>Renewal Date</th>
                        <th>Actions</th>
                    </tr>
                </thead>
                <tbody>
                    {% for asset in software %}
                    <tr>
                        <td>{{ asset.name }}</td>
                        <td>{{ asset.vendor }}</td>
                        <td><span class="badge bg-secondary">{{ asset.category }}</span></td>
                        <td>${{ "{:,.2f}".format(asset.monthly_cost) }}</td>
                        <td>
                            {% set licenses = asset.licenses %}
                            {% set active_users = asset.active_users %}
                            {% set utilization = (active_users / licenses * 100) if licenses > 0 else 0 %}
                            <div class="progress" style="height: 20px;">
                                <div class="progress-bar 
                                    {% if utilization >= 80 %}bg-success
                                    {% elif utilization >= 60 %}bg-info
                                    {% elif utilization >= 40 %}bg-warning
                                    {% else %}bg-danger{% endif %}" 
                                    role="progressbar" 
                                    style="width: {{ utilization }}%"
                                    aria-valuenow="{{ utilization }}" 
                                    aria-valuemin="0" 
                                    aria-valuemax="100">
                                    {{ "%.1f"|format(utilization) }}%
                                </div>
                            </div>
                            <small class="text-muted">{{ active_users }}/{{ licenses }} users</small>
                        </td>
                        <td><span class="badge bg-primary">{{ asset.department }}</span></td>
                        <td>
                            {% set renewal_date = asset.renewal_date %}
                            {% if renewal_date %}
                                {% set days_until = renewal_date | days_until %}
                                <span class="{% if days_until is not none and days_until < 30 %}text-danger{% elif days_until is not none and days_until < 90 %}text-warning{% endif %}">
                                    {{ renewal_date }}
                                    {% if days_until is not none %}
                                        <br><small class="text-muted">({{ days_until }} days)</small>
                                    {% endif %}
                                </span>
                            {% else %}
                                <span class="text-muted">Not set</span>
                            {% endif %}
                        </td>
                        <td>
                            <div class="btn-group">
                                <a href="{{ url_for('edit_software', asset_id=asset.id) }}" class="btn btn-sm btn-outline-primary">
                                    <i class="bi bi-pencil"></i>
                                </a>
                                <form method="POST" action="{{ url_for('delete_software', asset_id=asset.id) }}" class="d-inline">
                                    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                                    <button type="submit" class="btn btn-sm btn-outline-danger" onclick="return confirm('Are you sure you want to delete this software asset?')">
                                        <i class="bi bi-trash"></i>
                                    </button>
                                </form>
                            </div>
                        </td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
</div>
{% endblock %}
''',

    'software_form.html': '''{% extends "base.html" %}

{% block content %}
<div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pb-3 mb-3 border-bottom">
    <h1 class="h2">{{ action }} Software Asset</h1>
    <div class="btn-toolbar mb-2 mb-md-0">
        <a href="{{ url_for('software_page') }}" class="btn btn-outline-secondary">
            <i class="bi bi-arrow-left"></i> Back to Software
        </a>
    </div>
</div>

<div class="card">
    <div class="card-body">
        <form method="POST">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">

            <div class="row">
                <div class="col-md-6">
                    <div class="mb-3">
                        <label for="name" class="form-label">Software Name *</label>
                        <input type="text" class="form-control" id="name" name="name" 
                               value="{{ software.name if software else '' }}" required>
                    </div>
                </div>
                <div class="col-md-6">
                    <div class="mb-3">
                        <label for="vendor" class="form-label">Vendor</label>
                        <input type="text" class="form-control" id="vendor" name="vendor" 
                               value="{{ software.vendor if software else '' }}">
                    </div>
                </div>
            </div>

            <div class="row">
                <div class="col-md-4">
                    <div class="mb-3">
                        <label for="category" class="form-label">Category *</label>
                        <select class="form-select" id="category" name="category" required>
                            <option value="">Select Category</option>
                            <option value="Productivity" {{ 'selected' if software and software.category == 'Productivity' }}>Productivity</option>
                            <option value="Design" {{ 'selected' if software and software.category == 'Design' }}>Design</option>
                            <option value="CRM" {{ 'selected' if software and software.category == 'CRM' }}>CRM</option>
                            <option value="Communication" {{ 'selected' if software and software.category == 'Communication' }}>Communication</option>
                            <option value="Project Management" {{ 'selected' if software and software.category == 'Project Management' }}>Project Management</option>
                            <option value="Analytics" {{ 'selected' if software and software.category == 'Analytics' }}>Analytics</option>
                            <option value="Document Management" {{ 'selected' if software and software.category == 'Document Management' }}>Document Management</option>
                            <option value="Security" {{ 'selected' if software and software.category == 'Security' }}>Security</option>
                            <option value="Data Protection" {{ 'selected' if software and software.category == 'Data Protection' }}>Data Protection</option>
                        </select>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="mb-3">
                        <label for="monthly_cost" class="form-label">Monthly Cost ($) *</label>
                        <input type="number" step="0.01" class="form-control" id="monthly_cost" name="monthly_cost" 
                               value="{{ software.monthly_cost if software else '' }}" required>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="mb-3">
                        <label for="department" class="form-label">Department *</label>
                        <select class="form-select" id="department" name="department" required>
                            <option value="">Select Department</option>
                            <option value="IT" {{ 'selected' if software and software.department == 'IT' }}>IT</option>
                            <option value="Marketing" {{ 'selected' if software and software.department == 'Marketing' }}>Marketing</option>
                            <option value="Sales" {{ 'selected' if software and software.department == 'Sales' }}>Sales</option>
                            <option value="HR" {{ 'selected' if software and software.department == 'HR' }}>HR</option>
                            <option value="Development" {{ 'selected' if software and software.department == 'Development' }}>Development</option>
                            <option value="Finance" {{ 'selected' if software and software.department == 'Finance' }}>Finance</option>
                            <option value="Legal" {{ 'selected' if software and software.department == 'Legal' }}>Legal</option>
                        </select>
                    </div>
                </div>
            </div>

            <div class="row">
                <div class="col-md-4">
                    <div class="mb-3">
                        <label for="licenses" class="form-label">Total Licenses *</label>
                        <input type="number" class="form-control" id="licenses" name="licenses" 
                               value="{{ software.licenses if software else '' }}" required>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="mb-3">
                        <label for="active_users" class="form-label">Active Users *</label>
                        <input type="number" class="form-control" id="active_users" name="active_users" 
                               value="{{ software.active_users if software else '' }}" required>
                    </div>
                </div>
                <div class="col-md-4">
                    <div class="mb-3">
                        <label for="renewal_date" class="form-label">Renewal Date *</label>
                        <input type="date" class="form-control" id="renewal_date" name="renewal_date" 
                               value="{{ software.renewal_date if software else '' }}" required>
                    </div>
                </div>
            </div>

            <div class="mb-3">
                <label for="contract_details" class="form-label">Contract Details</label>
                <textarea class="form-control" id="contract_details" name="contract_details" rows="3">{{ software.contract_details if software else '' }}</textarea>
            </div>

            <button type="submit" class="btn btn-primary">Save Software</button>
            <a href="{{ url_for('software_page') }}" class="btn btn-secondary">Cancel</a>
        </form>
    </div>
</div>
{% endblock %}
''',

    # Add these to your templates dictionary
    'empty_clients.html': '''
<div class="text-center py-5">
    <div class="mb-4">
        <i class="bi bi-people display-1 text-muted"></i>
    </div>
    <h3 class="text-muted">No Clients Yet</h3>
    <p class="text-muted mb-4">Get started by adding your first client to track profitability and performance.</p>
    <a href="{{ url_for('add_client') }}" class="btn btn-primary btn-lg">
        <i class="bi bi-plus-circle"></i> Add Your First Client
    </a>
</div>
''',

    'empty_software.html': '''
<div class="text-center py-5">
    <div class="mb-4">
        <i class="bi bi-cpu display-1 text-muted"></i>
    </div>
    <h3 class="text-muted">No Software Assets Yet</h3>
    <p class="text-muted mb-4">Start optimizing your IT budget by adding software assets and tracking utilization.</p>
    <a href="{{ url_for('add_software') }}" class="btn btn-primary btn-lg">
        <i class="bi bi-plus-circle"></i> Add Your First Software
    </a>
</div>
''',

    'reports.html': '''{% extends "base.html" %}

{% block content %}
<div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pb-3 mb-3 border-bottom">
    <h1 class="h2">Reports & Analytics</h1>
    <div class="btn-toolbar mb-2 mb-md-0">
        <div class="btn-group me-2">
            <button type="button" class="btn btn-sm btn-outline-secondary" onclick="generateAllReports()">
                <i class="bi bi-arrow-clockwise"></i> Refresh All
            </button>
        </div>
    </div>
</div>

<!-- Report Cards -->
<div class="row">
    <!-- Client Performance Report -->
    <div class="col-md-6 col-lg-4 mb-4">
        <div class="card h-100">
            <div class="card-body">
                <div class="d-flex justify-content-between align-items-start mb-3">
                    <h5 class="card-title">
                        <i class="bi bi-people text-primary"></i> Client Performance
                    </h5>
                    <span class="badge bg-primary" id="client-count">0</span>
                </div>
                <p class="card-text">Detailed analysis of client profitability, satisfaction, and health scores.</p>
                <div class="btn-group w-100">
                    <button class="btn btn-outline-primary btn-sm" onclick="generateReport('client-performance')">
                        <i class="bi bi-eye"></i> View
                    </button>
                    <button class="btn btn-outline-success btn-sm" onclick="exportReport('client-performance', 'csv')">
                        <i class="bi bi-download"></i> CSV
                    </button>
                </div>
            </div>
        </div>
    </div>

    <!-- Financial Summary Report -->
    <div class="col-md-6 col-lg-4 mb-4">
        <div class="card h-100">
            <div class="card-body">
                <h5 class="card-title">
                    <i class="bi bi-cash-coin text-success"></i> Financial Summary
                </h5>
                <p class="card-text">Executive summary of revenue, costs, profitability, and financial metrics.</p>
                <div class="btn-group w-100">
                    <button class="btn btn-outline-primary btn-sm" onclick="generateReport('financial-summary')">
                        <i class="bi bi-eye"></i> View
                    </button>
                    <button class="btn btn-outline-success btn-sm" onclick="exportReport('financial-summary', 'csv')">
                        <i class="bi bi-download"></i> CSV
                    </button>
                </div>
            </div>
        </div>
    </div>

    <!-- Software Utilization Report -->
    <div class="col-md-6 col-lg-4 mb-4">
        <div class="card h-100">
            <div class="card-body">
                <div class="d-flex justify-content-between align-items-start mb-3">
                    <h5 class="card-title">
                        <i class="bi bi-cpu text-warning"></i> Software Utilization
                    </h5>
                    <span class="badge bg-warning" id="software-count">0</span>
                </div>
                <p class="card-text">Software license utilization, waste analysis, and optimization opportunities.</p>
                <div class="btn-group w-100">
                    <button class="btn btn-outline-primary btn-sm" onclick="generateReport('software-utilization')">
                        <i class="bi bi-eye"></i> View
                    </button>
                    <button class="btn btn-outline-success btn-sm" onclick="exportReport('software-utilization', 'csv')">
                        <i class="bi bi-download"></i> CSV
                    </button>
                </div>
            </div>
        </div>
    </div>

    <!-- Sales Opportunity Report -->
    <div class="col-md-6 col-lg-4 mb-4">
        <div class="card h-100">
            <div class="card-body">
                <div class="d-flex justify-content-between align-items-start mb-3">
                    <h5 class="card-title">
                        <i class="bi bi-graph-up text-info"></i> Sales Opportunities
                    </h5>
                    <span class="badge bg-info" id="opportunity-count">0</span>
                </div>
                <p class="card-text">Upsell, cross-sell, and growth opportunities with existing clients.</p>
                <div class="btn-group w-100">
                    <button class="btn btn-outline-primary btn-sm" onclick="generateReport('sales-opportunity')">
                        <i class="bi bi-eye"></i> View
                    </button>
                    <button class="btn btn-outline-success btn-sm" onclick="exportReport('sales-opportunity', 'csv')">
                        <i class="bi bi-download"></i> CSV
                    </button>
                </div>
            </div>
        </div>
    </div>

    <!-- IT Optimization Report -->
    <div class="col-md-6 col-lg-4 mb-4">
        <div class="card h-100">
            <div class="card-body">
                <div class="d-flex justify-content-between align-items-start mb-3">
                    <h5 class="card-title">
                        <i class="bi bi-gear text-danger"></i> IT Optimization
                    </h5>
                    <span class="badge bg-danger" id="optimization-count">0</span>
                </div>
                <p class="card-text">Cost optimization, contract negotiation, and efficiency improvements.</p>
                <div class="btn-group w-100">
                    <button class="btn btn-outline-primary btn-sm" onclick="generateReport('it-optimization')">
                        <i class="bi bi-eye"></i> View
                    </button>
                    <button class="btn btn-outline-success btn-sm" onclick="exportReport('it-optimization', 'csv')">
                        <i class="bi bi-download"></i> CSV
                    </button>
                </div>
            </div>
        </div>
    </div>
</div>

<!-- Report Results Section -->
<div class="row mt-4">
    <div class="col-12">
        <div class="card">
            <div class="card-header d-flex justify-content-between align-items-center">
                <h5 class="card-title mb-0">Report Results</h5>
                <div>
                    <span class="badge bg-secondary me-2" id="report-type">No Report Selected</span>
                    <span class="badge bg-light text-dark" id="generated-date">-</span>
                </div>
            </div>
            <div class="card-body">
                <div id="report-summary" class="mb-4">
                    <!-- Summary will be loaded here -->
                </div>
                <div id="report-results">
                    <div class="text-center text-muted py-5">
                        <i class="bi bi-graph-up display-4"></i>
                        <h4>No Report Generated</h4>
                        <p>Select a report from above to view results</p>
                    </div>
                </div>
            </div>
        </div>
    </div>
</div>
{% endblock %}

{% block scripts %}
<script>
// Global variable to store current report data
let currentReportData = null;

// Initialize report counts
document.addEventListener('DOMContentLoaded', function() {
    loadReportCounts();
});

async function loadReportCounts() {
    try {
        // Load client count
        const clientsResponse = await fetch('/api/client-profitability');
        const clients = await clientsResponse.json();
        document.getElementById('client-count').textContent = clients.length;

        // Load software count
        const softwareResponse = await fetch('/api/software-optimization');
        const software = await softwareResponse.json();
        document.getElementById('software-count').textContent = software.length;

        // Load opportunity count
        const opportunityResponse = await fetch('/api/predictive-insights');
        const opportunities = await opportunityResponse.json();
        document.getElementById('opportunity-count').textContent = opportunities.optimization_opportunities.length;

        // Load optimization count
        document.getElementById('optimization-count').textContent = software.filter(s => s.utilization_rate < 70).length;

    } catch (error) {
        console.error('Error loading report counts:', error);
    }
}

async function generateReport(reportType) {
    try {
        showLoading();

        const response = await fetch(`/api/generate-report/${reportType}`);
        const data = await response.json();

        if (response.ok) {
            currentReportData = data;
            displayReportResults(data);
        } else {
            throw new Error(data.error || 'Failed to generate report');
        }
    } catch (error) {
        showError(`Error generating report: ${error.message}`);
    } finally {
        hideLoading();
    }
}

function displayReportResults(reportData) {
    // Update report header
    const reportTypeMap = {
        'client_performance': 'Client Performance',
        'financial_summary': 'Financial Summary', 
        'software_utilization': 'Software Utilization',
        'sales_opportunity': 'Sales Opportunities',
        'it_optimization': 'IT Optimization'
    };

    document.getElementById('report-type').textContent = reportTypeMap[reportData.report_type] || reportData.report_type;
    document.getElementById('generated-date').textContent = reportData.summary?.generated_date || 'Just now';

    // Display summary
    displayReportSummary(reportData);

    // Display data
    displayReportData(reportData);
}

function displayReportSummary(reportData) {
    const summaryDiv = document.getElementById('report-summary');
    let summaryHTML = '<div class="row">';

    if (reportData.report_type === 'client_performance') {
        summaryHTML += `
            <div class="col-md-3">
                <div class="card bg-light">
                    <div class="card-body text-center">
                        <h3 class="text-primary">$${Math.round(reportData.summary.total_revenue).toLocaleString()}</h3>
                        <small class="text-muted">Total Monthly Revenue</small>
                    </div>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card bg-light">
                    <div class="card-body text-center">
                        <h3 class="text-success">${reportData.summary.active_clients}</h3>
                        <small class="text-muted">Active Clients</small>
                    </div>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card bg-light">
                    <div class="card-body text-center">
                        <h3 class="text-info">${reportData.summary.avg_satisfaction.toFixed(1)}/5</h3>
                        <small class="text-muted">Avg Satisfaction</small>
                    </div>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card bg-light">
                    <div class="card-body text-center">
                        <h3 class="text-warning">$${Math.round(reportData.summary.total_profit).toLocaleString()}</h3>
                        <small class="text-muted">Monthly Profit</small>
                    </div>
                </div>
            </div>
        `;
    } else if (reportData.report_type === 'software_utilization') {
        summaryHTML += `
            <div class="col-md-3">
                <div class="card bg-light">
                    <div class="card-body text-center">
                        <h3 class="text-primary">${reportData.summary.total_software_assets}</h3>
                        <small class="text-muted">Software Assets</small>
                    </div>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card bg-light">
                    <div class="card-body text-center">
                        <h3 class="text-success">$${Math.round(reportData.summary.total_monthly_cost).toLocaleString()}</h3>
                        <small class="text-muted">Monthly Cost</small>
                    </div>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card bg-light">
                    <div class="card-body text-center">
                        <h3 class="text-danger">$${Math.round(reportData.summary.total_potential_savings).toLocaleString()}</h3>
                        <small class="text-muted">Potential Savings</small>
                    </div>
                </div>
            </div>
            <div class="col-md-3">
                <div class="card bg-light">
                    <div class="card-body text-center">
                        <h3 class="text-warning">${reportData.summary.avg_utilization_rate.toFixed(1)}%</h3>
                        <small class="text-muted">Avg Utilization</small>
                    </div>
                </div>
            </div>
        `;
    }
    // Add other report types...

    summaryHTML += '</div>';
    summaryDiv.innerHTML = summaryHTML;
}

function displayReportData(reportData) {
    const resultsDiv = document.getElementById('report-results');

    if (reportData.report_type === 'client_performance') {
        let tableHTML = `
            <div class="table-responsive">
                <table class="table table-striped table-hover">
                    <thead>
                        <tr>
                            <th>Client</th>
                            <th>Industry</th>
                            <th>Service Tier</th>
                            <th>Revenue</th>
                            <th>Profit</th>
                            <th>Satisfaction</th>
                            <th>Health Score</th>
                            <th>Status</th>
                        </tr>
                    </thead>
                    <tbody>
        `;

        reportData.data.forEach(client => {
            const healthClass = client.health_status === 'Excellent' ? 'success' : 
                              client.health_status === 'Good' ? 'info' :
                              client.health_status === 'Fair' ? 'warning' : 'danger';

            tableHTML += `
                <tr>
                    <td><strong>${client.client_name}</strong></td>
                    <td>${client.industry}</td>
                    <td><span class="badge bg-secondary">${client.service_tier}</span></td>
                    <td>$${client.monthly_revenue.toLocaleString()}</td>
                    <td>$${Math.round(client.monthly_profit).toLocaleString()}</td>
                    <td>
                        <div class="d-flex align-items-center">
                            <span class="me-2">${client.satisfaction_score}/5</span>
                            <div class="text-warning">
                                ${'★'.repeat(Math.floor(client.satisfaction_score))}${'☆'.repeat(5-Math.floor(client.satisfaction_score))}
                            </div>
                        </div>
                    </td>
                    <td>
                        <span class="badge bg-${healthClass}">${client.health_score} - ${client.health_status}</span>
                    </td>
                    <td>
                        <span class="badge ${client.status === 'Active' ? 'bg-success' : 'bg-secondary'}">${client.status}</span>
                    </td>
                </tr>
            `;
        });

        tableHTML += `
                    </tbody>
                </table>
            </div>
            <div class="mt-3 text-muted">
                Showing ${reportData.total_records} clients • Generated ${reportData.summary.generated_date}
            </div>
        `;

        resultsDiv.innerHTML = tableHTML;
    } else if (reportData.report_type === 'software_utilization') {
        let tableHTML = `
            <div class="table-responsive">
                <table class="table table-striped table-hover">
                    <thead>
                        <tr>
                            <th>Software</th>
                            <th>Department</th>
                            <th>Utilization</th>
                            <th>Monthly Cost</th>
                            <th>Potential Savings</th>
                            <th>Priority</th>
                            <th>Renewal</th>
                        </tr>
                    </thead>
                    <tbody>
        `;

        reportData.data.forEach(software => {
            const priorityClass = software.optimization_priority === 'High' ? 'danger' :
                                software.optimization_priority === 'Medium' ? 'warning' : 'success';

            tableHTML += `
                <tr>
                    <td><strong>${software.software_name}</strong><br><small class="text-muted">${software.vendor}</small></td>
                    <td><span class="badge bg-primary">${software.department}</span></td>
                    <td>
                        <div class="progress" style="height: 20px;">
                            <div class="progress-bar 
                                ${parseFloat(software.utilization_rate) >= 80 ? 'bg-success' :
                                  parseFloat(software.utilization_rate) >= 60 ? 'bg-info' :
                                  parseFloat(software.utilization_rate) >= 40 ? 'bg-warning' : 'bg-danger'}" 
                                role="progressbar" 
                                style="width: ${software.utilization_rate}"
                                aria-valuenow="${parseFloat(software.utilization_rate)}" 
                                aria-valuemin="0" 
                                aria-valuemax="100">
                                ${software.utilization_rate}
                            </div>
                        </div>
                        <small class="text-muted">${software.active_users}/${software.total_licenses} users</small>
                    </td>
                    <td>$${software.monthly_cost.toLocaleString()}</td>
                    <td class="text-danger">$${Math.round(software.potential_savings).toLocaleString()}</td>
                    <td><span class="badge bg-${priorityClass}">${software.optimization_priority}</span></td>
                    <td>${software.renewal_alert || software.renewal_date || '-'}</td>
                </tr>
            `;
        });

        tableHTML += `
                    </tbody>
                </table>
            </div>
            <div class="mt-3 text-muted">
                Showing ${reportData.total_records} software assets • Generated ${reportData.summary.generated_date}
            </div>
        `;

        resultsDiv.innerHTML = tableHTML;
    }
    // Add other report types display logic...
}

async function exportReport(reportType, formatType) {
    try {
        showLoading();

        const response = await fetch(`/api/export-report/${reportType}/${formatType}`);

        if (response.ok) {
            // Trigger download
            const blob = await response.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.style.display = 'none';
            a.href = url;
            a.download = response.headers.get('Content-Disposition')?.split('filename=')[1] || `${reportType}.${formatType}`;
            document.body.appendChild(a);
            a.click();
            window.URL.revokeObjectURL(url);

            showSuccess('Report exported successfully!');
        } else {
            const error = await response.json();
            throw new Error(error.error || 'Export failed');
        }
    } catch (error) {
        showError(`Error exporting report: ${error.message}`);
    } finally {
        hideLoading();
    }
}

function generateAllReports() {
    // Generate all reports sequentially
    const reports = ['client-performance', 'financial-summary', 'software-utilization', 'sales-opportunity', 'it-optimization'];

    showLoading();

    let currentIndex = 0;

    function generateNextReport() {
        if (currentIndex < reports.length) {
            generateReport(reports[currentIndex]).finally(() => {
                currentIndex++;
                setTimeout(generateNextReport, 1000); // Wait 1 second between reports
            });
        } else {
            hideLoading();
            showSuccess('All reports refreshed!');
        }
    }

    generateNextReport();
}

// Utility functions for notifications
function showLoading() {
    // You can implement a loading spinner here
    console.log('Loading...');
}

function hideLoading() {
    console.log('Loading complete');
}

function showSuccess(message) {
    flash(message, 'success'); // Assuming you have a flash function
}

function showError(message) {
    flash(message, 'danger'); // Assuming you have a flash function
}
</script>
{% endblock %}
''',

    'profile.html': '''{% extends "base.html" %}

{% block content %}
<div class="d-flex justify-content-between flex-wrap flex-md-nowrap align-items-center pb-3 mb-3 border-bottom">
    <h1 class="h2">User Profile</h1>
</div>

<div class="row">
    <div class="col-md-4">
        <div class="card">
            <div class="card-body text-center">
                <div class="mb-3">
                    <i class="bi bi-person-circle display-1 text-primary"></i>
                </div>
                <h3>{{ user.username }}</h3>
                <p class="text-muted">{{ user.email }}</p>
                <span class="badge bg-info">{{ user.role }}</span>
            </div>
        </div>
    </div>

    <div class="col-md-8">
        <div class="card">
            <div class="card-header">
                <h5 class="card-title mb-0">Profile Information</h5>
            </div>
            <div class="card-body">
                <form>
                    <div class="row">
                        <div class="col-md-6">
                            <div class="mb-3">
                                <label class="form-label">Username</label>
                                <input type="text" class="form-control" value="{{ user.username }}" readonly>
                            </div>
                        </div>
                        <div class="col-md-6">
                            <div class="mb-3">
                                <label class="form-label">Email</label>
                                <input type="email" class="form-control" value="{{ user.email }}" readonly>
                            </div>
                        </div>
                    </div>

                    <div class="mb-3">
                        <label class="form-label">Role</label>
                        <input type="text" class="form-control" value="{{ user.role }}" readonly>
                    </div>

                    <div class="mb-3">
                        <label class="form-label">Member Since</label>
                        <input type="text" class="form-control" value="Recently" readonly>
                    </div>

                    <div class="alert alert-info">
                        <i class="bi bi-info-circle"></i> Contact an administrator to update your profile information.
                    </div>
                </form>
            </div>
        </div>
    </div>
</div>
{% endblock %}
''',

    '404.html': '''{% extends "base.html" %}

{% block content %}
<div class="text-center py-5">
    <h1 class="display-1 text-primary">404</h1>
    <h2 class="mb-4">Page Not Found</h2>
    <p class="lead mb-4">The page you're looking for doesn't exist or has been moved.</p>
    <a href="{{ url_for('dashboard') }}" class="btn btn-primary">
        <i class="bi bi-house"></i> Go to Dashboard
    </a>
</div>
{% endblock %}
''',

    '500.html': '''{% extends "base.html" %}

{% block content %}
<div class="text-center py-5">
    <h1 class="display-1 text-danger">500</h1>
    <h2 class="mb-4">Internal Server Error</h2>
    <p class="lead mb-4">Something went wrong on our end. Please try again later.</p>
    <a href="{{ url_for('dashboard') }}" class="btn btn-primary">
        <i class="bi bi-house"></i> Go to Dashboard
    </a>
</div>
{% endblock %}
''',

    '403.html': '''{% extends "base.html" %}

{% block content %}
<div class="text-center py-5">
    <h1 class="display-1 text-warning">403</h1>
    <h2 class="mb-4">Access Forbidden</h2>
    <p class="lead mb-4">You don't have permission to access this resource.</p>
    <a href="{{ url_for('dashboard') }}" class="btn btn-primary">
        <i class="bi bi-house"></i> Go to Dashboard
    </a>
</div>
{% endblock %}
''',

    '401.html': '''{% extends "base.html" %}

{% block content %}
<div class="text-center py-5">
    <h1 class="display-1 text-info">401</h1>
    <h2 class="mb-4">Unauthorized</h2>
    <p class="lead mb-4">Please log in to access this page.</p>
    <a href="{{ url_for('login') }}" class="btn btn-primary">
        <i class="bi bi-box-arrow-in-right"></i> Login
    </a>
</div>
{% endblock %}
'''
}

# Create templates directory and files
if not os.path.exists('templates'):
    os.makedirs('templates')

for filename, content in templates.items():
    with open(f'templates/{filename}', 'w', encoding='utf-8') as f:
        f.write(content)

if __name__ == '__main__':
    print("MSP Business Intelligence Application")
    print("=====================================")
    print("Features:")
    print("✅ User Authentication & Authorization")
    print("✅ Client Management (CRUD Operations)")
    print("✅ Software Asset Management (CRUD Operations)")
    print("✅ Data Export Functionality")
    print("✅ Advanced Filtering & Search")
    print("✅ Responsive Design with Bootstrap")
    print("✅ Audit Logging & Security")
    print("✅ Error Handling & Logging")
    print("\nStarting server...")
    print("Default Admin Credentials: admin / admin123")
    app.run(debug=True, host='0.0.0.0', port=5000)