# BTActivityPlan – Project Tracker System

A Django-based web application for tracking projects, activities, and departmental progress within an organization.

## 📌 Overview

Many organizations still rely on whiteboards or spreadsheets to monitor project progress, which makes tracking, accountability, and reporting difficult.

BTActivityPlan digitizes this process by providing a **centralized web-based system** where users can track projects, monitor progress, and view activity status in one place.

The system is built using Django and focuses on simplicity, clarity, and ease of use.

---

## ✨ Key Features

- 📋 Project and activity tracking
- 🗂️ Department-based organization
- 📊 Project status and progress monitoring
- 🖥️ Web-based dashboard
- 🔐 Role-Based Access Control (RBAC) to manage user permissions

---

## 🛠️ Tech Stack

- **Backend:** Django (Python)
- **Frontend:** Django Templates (HTML, CSS)
- **Database:** Postgres (development)
- **Tools:** Git, GitLab, Virtual Environment (venv)

---

## 👩🏽‍💻 My Role

- Designed and implemented the entire system
- Created Django models for projects and activities
- Built views and templates for the web interface
- Implemented project progress and status logic
- Managed migrations and application structure

---

## 🔄 How the System Works

1. Projects and activities are created in the system
2. Each project has a defined status and progress level
3. Data is stored and managed using Django models
4. Views render project information using Django templates
5. Users can monitor project progress through the web interface
6. User roles define what each user can access:
   - Admins can manage all projects and users
   - Department managers can update their department projects
   - Team members can view and update their assigned activities
   - Managers and Chief Managers can approve project change requests

---

📸 Screenshots / Demo

<p align="center">
<img src="screenshots/dashboard.png"  width="400"/>
<img src="screenshots/project_list.png" width="400"/>
<img src="screenshots/project_change_requests.png" width="400"/>
</p>

## 🚀 Getting Started

### Prerequisites

- Python 3.x
- Virtual environment (venv)

### Setup Instructions

```bash
git clone https://gitlab.com/sophienasuna/btactivityplan.git
cd BTActivityPlan
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```
