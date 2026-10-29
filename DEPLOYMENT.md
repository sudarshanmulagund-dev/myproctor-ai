# ONLINE AI PROCTORING SYSTEM - Deployment Guide

This guide will help you deploy the AI Proctoring System to production so it can be accessed online by users.

## Prerequisites

- Python 3.10 or higher
- MySQL 8.0+ (recommended) or PostgreSQL
- Domain name with SSL certificate
- Server with at least 2GB RAM and 20GB storage
- Nginx (recommended) or Apache web server

## Quick Deployment Options

### Option 1: Docker Deployment (Recommended)

The easiest way to deploy is using Docker:

```bash
# Build the Docker image
docker build -t ai-proctoring-system .

# Run the container
docker run -d -p 5000:5000 \
  -e SECRET_KEY=your-secret-key \
  -e OAPS_MYSQL_USER=root \
  -e OAPS_MYSQL_PASSWORD=your-password \
  -e OAPS_MYSQL_HOST=db \
  -e OAPS_MYSQL_DATABASE=ai_proctoring \
  --name ai-proctoring ai-proctoring-system
```

### Option 2: Traditional Server Deployment

#### Step 1: Set Up the Server

```bash
# Update system packages
sudo apt update && sudo apt upgrade -y

# Install Python and pip
sudo apt install python3 python3-pip python3-venv -y

# Install MySQL
sudo apt install mysql-server -y
sudo mysql_secure_installation

# Install Nginx
sudo apt install nginx -y

# Install required system packages for OpenCV
sudo apt install libgl1-mesa-glx libglib2.0-0 -y
```

#### Step 2: Set Up the Application

```bash
# Clone or upload your application
cd /var/www
git clone <your-repo-url> ai-proctoring
cd ai-proctoring

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment file
cp .env.example .env
nano .env  # Edit with your actual values
```

#### Step 3: Configure Database

```bash
# Create MySQL database
sudo mysql -u root -p
```

```sql
CREATE DATABASE ai_proctoring_system;
CREATE USER 'proctor_user'@'localhost' IDENTIFIED BY 'your_password';
GRANT ALL PRIVILEGES ON ai_proctoring_system.* TO 'proctor_user'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

#### Step 4: Initialize Database

```bash
# Set FLASK_ENV to production
export FLASK_ENV=production

# Initialize database
python seed.py
```

#### Step 5: Set Up Gunicorn

```bash
# Install gunicorn
pip install gunicorn gevent

# Test gunicorn
gunicorn -w 4 -k gevent -b 0.0.0.0:5000 wsgi:app
```

#### Step 6: Configure Nginx

Create Nginx configuration:

```bash
sudo nano /etc/nginx/sites-available/ai-proctoring
```

Add this configuration:

```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /static {
        alias /var/www/ai-proctoring/static;
    }

    location /uploads {
        alias /var/www/ai-proctoring/static/uploads;
    }
}
```

Enable the site:

```bash
sudo ln -s /etc/nginx/sites-available/ai-proctoring /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

#### Step 7: Set Up SSL with Let's Encrypt

```bash
# Install Certbot
sudo apt install certbot python3-certbot-nginx -y

# Obtain SSL certificate
sudo certbot --nginx -d your-domain.com

# Auto-renewal is configured automatically
```

#### Step 8: Set Up Systemd Service

Create systemd service file:

```bash
sudo nano /etc/systemd/system/ai-proctoring.service
```

Add this content:

```ini
[Unit]
Description=AI Proctoring System
After=network.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=/var/www/ai-proctoring
Environment="PATH=/var/www/ai-proctoring/venv/bin"
ExecStart=/var/www/ai-proctoring/venv/bin/gunicorn -w 4 -k gevent -b 127.0.0.1:5000 wsgi:app
Restart=always

[Install]
WantedBy=multi-user.target
```

Enable and start the service:

```bash
sudo systemctl daemon-reload
sudo systemctl enable ai-proctoring
sudo systemctl start ai-proctoring
sudo systemctl status ai-proctoring
```

## Environment Variables

Configure these in your `.env` file:

- `SECRET_KEY`: Random secret key for Flask sessions
- `OAPS_MYSQL_USER`: MySQL username
- `OAPS_MYSQL_PASSWORD`: MySQL password
- `OAPS_MYSQL_HOST`: MySQL host (localhost or remote)
- `OAPS_MYSQL_DATABASE`: Database name
- `MAIL_SERVER`: SMTP server for OTP emails
- `MAIL_USERNAME`: SMTP username
- `MAIL_PASSWORD`: SMTP password
- `TWILIO_ACCOUNT_SID`: For SMS OTP (optional)
- `TWILIO_AUTH_TOKEN`: For SMS OTP (optional)
- `TWILIO_PHONE_NUMBER`: For SMS OTP (optional)

## Security Recommendations

1. **Change the SECRET_KEY**: Generate a random secret key
   ```bash
   python -c 'import secrets; print(secrets.token_hex(32))'
   ```

2. **Use HTTPS**: Always use SSL/TLS in production

3. **Database Security**: Use strong passwords and restrict database access

4. **Firewall**: Configure firewall to only allow necessary ports
   ```bash
   sudo ufw allow 80/tcp
   sudo ufw allow 443/tcp
   sudo ufw allow 22/tcp
   sudo ufw enable
   ```

5. **Regular Updates**: Keep system and dependencies updated

6. **Backups**: Set up regular database backups

## Cloud Deployment Options

### AWS EC2

1. Launch an EC2 instance (Ubuntu 20.04+)
2. Follow the traditional server deployment steps
3. Configure security groups for ports 80, 443, 22
4. Use Elastic IP for static IP

### Google Cloud Platform

1. Create a Compute Engine instance
2. Follow traditional deployment steps
3. Configure firewall rules
4. Set up Cloud DNS for your domain

### DigitalOcean

1. Create a Droplet (Ubuntu 20.04+)
2. Follow traditional deployment steps
3. Use DigitalOcean managed databases (optional)

## Monitoring and Maintenance

### Check Logs

```bash
# Application logs
sudo journalctl -u ai-proctoring -f

# Nginx logs
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log
```

### Restart Services

```bash
sudo systemctl restart ai-proctoring
sudo systemctl restart nginx
```

### Database Backup

```bash
# Backup
mysqldump -u root -p ai_proctoring_system > backup.sql

# Restore
mysql -u root -p ai_proctoring_system < backup.sql
```

## Troubleshooting

### Application won't start
- Check logs: `sudo journalctl -u ai-proctoring`
- Verify database connection
- Check environment variables

### Nginx 502 Bad Gateway
- Ensure gunicorn is running
- Check gunicorn is listening on correct port
- Verify Nginx configuration

### Database connection errors
- Verify MySQL is running: `sudo systemctl status mysql`
- Check credentials in .env file
- Ensure database exists

## Performance Optimization

1. **Increase Gunicorn workers**: Adjust based on CPU cores
2. **Enable caching**: Consider Redis for session storage
3. **Use CDN**: Serve static files via CDN
4. **Database optimization**: Add indexes, optimize queries
5. **Load balancing**: Use multiple servers behind load balancer

## Support

For issues or questions:
- Check application logs
- Review Nginx error logs
- Verify database connectivity
- Ensure all dependencies are installed
