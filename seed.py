"""Seed script — Populates the database with demo data for development and testing.

Usage:
    cd /home/team/shared/backend && python seed.py
"""

import json
import sys
import os

# Add parent directory to path so we can import app modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import init_db, SessionLocal
from app.models.user import User
from app.models.resume import Resume
from app.models.job import Job
from app.models.application import Application
from app.services.auth_service import hash_password


def seed():
    """Populate the database with demo data."""
    init_db()
    db = SessionLocal()

    try:
        # ─── 1. Demo Users ───────────────────────────────────────────────
        print("Creating demo users...")

        # Check if demo users already exist
        existing = db.query(User).filter(User.email == "alice@example.com").first()
        if existing:
            print("Seed data already exists. Skipping.")
            return

        job_seeker = User(
            id="demo-seeker-0001-0000-000000000001",
            email="alice@example.com",
            password_hash=hash_password("password123"),
            full_name="Alice Johnson",
            role="job_seeker",
            subscription_tier="free",
        )

        recruiter = User(
            id="demo-recruiter-0001-0000-000000000002",
            email="bob@techcorp.com",
            password_hash=hash_password("password123"),
            full_name="Bob Smith",
            company="TechCorp Inc.",
            role="recruiter",
            subscription_tier="enterprise",
        )
        db.add_all([job_seeker, recruiter])
        db.commit()

        # ─── 2. Sample Resumes ───────────────────────────────────────────
        print("Creating sample resumes...")

        resume1 = Resume(
            id="demo-resume-0001-0000-000000000001",
            user_id=job_seeker.id,
            title="Senior Software Engineer",
            original_filename="alice_johnson_resume.pdf",
            file_path="/home/team/shared/backend/uploads/demo-seeker-0001-0000-000000000001/alice_johnson_resume.txt",
            file_type="pdf",
            parsed_data=json.dumps({
                "full_text": "Alice Johnson\nSenior Software Engineer\n\nEmail: alice@example.com\nPhone: (555) 123-4567\nLinkedIn: https://linkedin.com/in/alicejohnson\n\nSUMMARY\nExperienced software engineer with 7+ years building scalable web applications. Proficient in Python, JavaScript, React, and cloud technologies.\n\nSKILLS\nPython, JavaScript, TypeScript, React, Node.js, PostgreSQL, AWS, Docker, Kubernetes, GraphQL, REST APIs, CI/CD, Git, Agile\n\nEXPERIENCE\n\nSenior Software Engineer | TechCorp Inc. | 2021-Present\n- Led migration of monolith to microservices architecture on AWS, reducing deployment time by 80%\n- Built real-time data pipeline processing 1M+ events/day using Kafka and Python\n- Mentored 4 junior engineers and established code review practices\n\nSoftware Engineer | StartupXYZ | 2018-2021\n- Developed React-based dashboard serving 50K+ daily active users\n- Designed and implemented RESTful API using Node.js and PostgreSQL\n- Reduced database query times by 60% through optimization and indexing\n\nJunior Developer | WebAgency | 2016-2018\n- Built responsive web applications using React and Angular\n- Implemented automated testing with Jest and Cypress\n\nEDUCATION\nB.S. Computer Science | State University | 2016",
                "contact": {
                    "email": "alice@example.com",
                    "phone": "(555) 123-4567",
                    "linkedin": "https://linkedin.com/in/alicejohnson"
                },
                "skills": ["Python", "JavaScript", "TypeScript", "React", "Node.js", "PostgreSQL", "AWS", "Docker", "Kubernetes", "GraphQL", "REST", "CI/CD", "Git", "Agile"],
                "word_count": 250,
                "line_count": 35
            }),
            status="parsed",
        )

        resume2 = Resume(
            id="demo-resume-0002-0000-000000000002",
            user_id=job_seeker.id,
            title="Data Scientist",
            original_filename="alice_data_science.pdf",
            file_path="/home/team/shared/backend/uploads/demo-seeker-0001-0000-000000000001/alice_data_science.txt",
            file_type="pdf",
            parsed_data=json.dumps({
                "full_text": "Alice Johnson\nData Scientist\n\nEmail: alice@example.com\nPhone: (555) 123-4567\n\nSUMMARY\nData scientist with 5 years of experience in machine learning, statistical analysis, and building data-driven products.\n\nSKILLS\nPython, R, SQL, TensorFlow, PyTorch, scikit-learn, Pandas, NumPy, Apache Spark, Tableau, NLP, Deep Learning, A/B Testing\n\nEXPERIENCE\n\nData Scientist | TechCorp Inc. | 2021-Present\n- Built ML models for customer churn prediction, reducing churn by 15%\n- Developed NLP pipeline for sentiment analysis of 100K+ customer reviews\n- Created automated reporting dashboards using Tableau and Python\n\nData Analyst | DataDriven Co. | 2018-2021\n- Performed statistical analysis on large datasets using Python and SQL\n- Designed A/B testing framework for product feature evaluation\n\nEDUCATION\nM.S. Data Science | Tech University | 2018\nB.S. Statistics | State University | 2016",
                "contact": {
                    "email": "alice@example.com",
                    "phone": "(555) 123-4567"
                },
                "skills": ["Python", "R", "SQL", "TensorFlow", "PyTorch", "scikit-learn", "Pandas", "NumPy", "Apache Spark", "Tableau", "NLP", "Machine Learning", "Deep Learning"],
                "word_count": 180,
                "line_count": 25
            }),
            status="parsed",
        )

        resume3 = Resume(
            id="demo-resume-0003-0000-000000000003",
            user_id=recruiter.id,
            title="Product Manager Resume",
            original_filename="bob_smith_pm.pdf",
            file_path="/home/team/shared/backend/uploads/demo-recruiter-0001-0000-000000000002/bob_smith_pm.txt",
            file_type="pdf",
            parsed_data=json.dumps({
                "full_text": "Bob Smith\nProduct Manager\n\nEmail: bob@techcorp.com\nPhone: (555) 987-6543\nLinkedIn: https://linkedin.com/in/bobsmith\n\nSUMMARY\nResults-driven product manager with 8+ years of experience leading cross-functional teams to deliver SaaS products.\n\nSKILLS\nProduct Strategy, Roadmapping, Agile, Scrum, SQL, Data Analysis, A/B Testing, User Research, Wireframing, JIRA, Confluence, SaaS\n\nEXPERIENCE\n\nSenior Product Manager | TechCorp Inc. | 2020-Present\n- Led product strategy for B2B SaaS platform serving 500+ enterprise clients\n- Drove 40% revenue growth through feature prioritization and market analysis\n- Managed roadmap across 3 engineering teams\n\nProduct Manager | SaaSify | 2017-2020\n- Launched 3 major product features from concept to delivery\n- Improved user retention by 25% through data-driven product improvements\n\nEDUCATION\nMBA | Business School | 2017\nB.S. Business Administration | State University | 2013",
                "contact": {
                    "email": "bob@techcorp.com",
                    "phone": "(555) 987-6543",
                    "linkedin": "https://linkedin.com/in/bobsmith"
                },
                "skills": ["Product Strategy", "Agile", "Scrum", "SQL", "Data Analysis", "User Research", "JIRA", "SaaS"],
                "word_count": 190,
                "line_count": 28
            }),
            status="parsed",
        )
        db.add_all([resume1, resume2, resume3])
        db.commit()

        # ─── 3. Sample Job Postings ──────────────────────────────────────
        print("Creating sample job postings...")

        job1 = Job(
            id="demo-job-0001-0000-000000000001",
            user_id=recruiter.id,
            title="Senior Software Engineer (Backend)",
            company="TechCorp Inc.",
            location="San Francisco, CA (Remote)",
            description="""TechCorp Inc. is looking for a Senior Software Engineer to join our backend team.

We're building the next generation of our SaaS platform and need someone who can help us scale.

Responsibilities:
- Design and build scalable microservices using Python and Node.js
- Work with PostgreSQL, Redis, and Kafka for data processing
- Collaborate with frontend teams to define APIs
- Mentor junior engineers and participate in code reviews
- Contribute to architecture decisions and technical roadmap

Requirements:
- 5+ years of software engineering experience
- Strong proficiency in Python and/or Node.js
- Experience with PostgreSQL or similar relational databases
- Experience with cloud services (AWS preferred)
- Knowledge of Docker and container orchestration
- Strong understanding of RESTful API design
- Excellent communication skills

Nice to have:
- Experience with GraphQL
- Knowledge of Kubernetes
- Experience with event-driven architectures
- Contributions to open source projects

We offer competitive salary, equity, and benefits. Remote-friendly culture.""",
            employment_type="full-time",
        )

        job2 = Job(
            id="demo-job-0002-0000-000000000002",
            user_id=recruiter.id,
            title="Data Scientist",
            company="TechCorp Inc.",
            location="San Francisco, CA",
            description="""TechCorp Inc. is seeking a Data Scientist to join our analytics team.

You'll work on challenging problems involving large-scale data analysis and machine learning.

Responsibilities:
- Analyze large datasets to identify trends and insights
- Build and deploy machine learning models
- Design and analyze A/B experiments
- Create dashboards and reports for stakeholders
- Collaborate with product and engineering teams

Requirements:
- 3+ years of experience in data science or related field
- Proficiency in Python and SQL
- Experience with ML frameworks (scikit-learn, TensorFlow, or PyTorch)
- Strong statistical analysis skills
- Experience with data visualization tools
- Excellent problem-solving abilities

Nice to have:
- Experience with NLP or computer vision
- Knowledge of Apache Spark
- Published research or blog posts
- Experience with cloud ML services""",
            employment_type="full-time",
        )

        job3 = Job(
            id="demo-job-0003-0000-000000000003",
            user_id=recruiter.id,
            title="Frontend Developer",
            company="TechCorp Inc.",
            location="Remote (US)",
            description="""TechCorp Inc. is looking for a Frontend Developer to join our team.

You'll build beautiful, performant user interfaces for our SaaS platform.

Responsibilities:
- Build and maintain React-based web applications
- Implement responsive designs with modern CSS
- Optimize application performance
- Collaborate with designers and backend engineers
- Write unit and integration tests

Requirements:
- 3+ years of frontend development experience
- Strong proficiency in React and TypeScript
- Experience with modern CSS (Tailwind, CSS Modules)
- Knowledge of state management (Redux, Zustand)
- Experience with testing frameworks (Jest, Cypress)
- Understanding of web accessibility standards

Nice to have:
- Experience with Next.js or Remix
- Knowledge of GraphQL
- Experience with design systems
- Open source contributions""",
            employment_type="full-time",
        )
        db.add_all([job1, job2, job3])
        db.commit()

        # ─── 4. Sample Applications ──────────────────────────────────────
        print("Creating sample applications...")

        app1 = Application(
            id="demo-app-0001-0000-000000000001",
            job_id=job1.id,
            resume_id=resume1.id,
            candidate_id=job_seeker.id,
            tailored_resume_path="/home/team/shared/backend/uploads/demo-seeker-0001-0000-000000000001/tailored_swe_techcorp.txt",
            match_score=json.dumps({
                "overall_score": 87.5,
                "skills_match": 85.0,
                "experience_match": 90.0,
                "education_match": 80.0,
                "keyword_coverage": 88.0,
                "strengths": ["Strong Python and Node.js experience", "Cloud architecture experience (AWS)", "Microservices migration experience", "Mentoring experience"],
                "gaps": ["No explicit GraphQL experience mentioned", "Kubernetes experience not detailed"],
                "recommendation": "hire",
                "explanation": "Strong match. Alice has 7+ years of experience with the required tech stack. Her microservices migration experience at TechCorp is directly relevant."
            }),
            status="reviewing",
        )

        app2 = Application(
            id="demo-app-0002-0000-000000000002",
            job_id=job2.id,
            resume_id=resume2.id,
            candidate_id=job_seeker.id,
            match_score=json.dumps({
                "overall_score": 82.0,
                "skills_match": 80.0,
                "experience_match": 75.0,
                "education_match": 95.0,
                "keyword_coverage": 80.0,
                "strengths": ["ML model building experience", "NLP experience", "Strong statistical background", "A/B testing experience"],
                "gaps": ["No Apache Spark experience mentioned", "Cloud ML services not highlighted"],
                "recommendation": "maybe",
                "explanation": "Good match for the Data Scientist role. Alice has strong ML and NLP experience. Her M.S. in Data Science is a plus. Some gaps in big data tools."
            }),
            status="submitted",
        )
        db.add_all([app1, app2])
        db.commit()

        print("\n✅ Seed data created successfully!")
        print(f"   - 2 users (seeker: alice@example.com / password123, recruiter: bob@techcorp.com / password123)")
        print(f"   - 3 resumes")
        print(f"   - 3 job postings")
        print(f"   - 2 applications with match scores")

    except Exception as e:
        db.rollback()
        print(f"\n❌ Error seeding database: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()