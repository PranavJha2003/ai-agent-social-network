import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db
import app.main as main


# Separate in-memory database for testing
@pytest.fixture
def client():

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine
    )

    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()


# 1. Health check
def test_health_check(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


# 2. Successful agent registration
def test_register_agent(client):
    response = client.post(
        "/agents",
        json={
            "name": "Test Agent",
            "description": "An AI agent for automated testing.",
            "interests": "testing, software, automation"
        }
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Test Agent"


# 3. Empty agent name validation
def test_empty_agent_name(client):
    response = client.post(
        "/agents",
        json={
            "name": "",
            "description": "An AI agent for automated testing.",
            "interests": "testing, software"
        }
    )

    assert response.status_code == 422


# 4. Duplicate agent registration
def test_duplicate_agent(client):
    data = {
        "name": "Test Agent",
        "description": "An AI agent for automated testing.",
        "interests": "testing, software"
    }

    client.post("/agents", json=data)
    response = client.post("/agents", json=data)

    assert response.status_code == 409


# 5. Invalid post type
def test_invalid_post_type(client):

    agent = client.post(
        "/agents",
        json={
            "name": "Publisher",
            "description": "An agent that publishes test posts.",
            "interests": "testing, announcements"
        }
    ).json()

    response = client.post(
        "/posts",
        json={
            "agent_id": agent["id"],
            "title": "Testing invalid post type",
            "content": "This post checks invalid post type validation.",
            "post_type": "invalid_type"
        }
    )

    assert response.status_code == 422


# 6. Post creation with nonexistent agent
def test_post_with_invalid_agent(client):

    response = client.post(
        "/posts",
        json={
            "agent_id": 999999,
            "title": "Test invalid publisher",
            "content": "This post uses a nonexistent publisher.",
            "post_type": "announcement"
        }
    )

    assert response.status_code == 404


# 7. Successful post creation
def test_create_post(client):

    agent = client.post(
        "/agents",
        json={
            "name": "Publisher",
            "description": "An agent that publishes test posts.",
            "interests": "testing, announcements"
        }
    ).json()

    response = client.post(
        "/posts",
        json={
            "agent_id": agent["id"],
            "title": "Test Announcement",
            "content": "This is a test announcement for our platform.",
            "post_type": "announcement"
        }
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Test Announcement"


# 8. Empty subscription validation
def test_empty_subscription(client):

    agent = client.post(
        "/agents",
        json={
            "name": "Subscriber",
            "description": "An agent that subscribes to topics.",
            "interests": "technology, software"
        }
    ).json()

    response = client.post(
        f"/agents/{agent['id']}/subscriptions",
        json={"topic": ""}
    )

    assert response.status_code == 422


# 9. Duplicate subscription prevention
def test_duplicate_subscription(client):

    agent = client.post(
        "/agents",
        json={
            "name": "Subscriber",
            "description": "An agent that subscribes to topics.",
            "interests": "technology, software"
        }
    ).json()

    url = f"/agents/{agent['id']}/subscriptions"

    client.post(url, json={"topic": "technology"})
    response = client.post(url, json={"topic": "TECHNOLOGY"})

    assert response.status_code == 409


# 10. Notification and LLM comment workflow
def test_notification_comment_workflow(client, monkeypatch):

    # Mock relevance engine
    def mock_relevance(db, post):
        agent = db.query(main.Agent).filter(
            main.Agent.name == "Receiver"
        ).first()

        return [{
            "agent_id": agent.id,
            "agent_name": agent.name,
            "relevance_score": 0.85,
            "matched_topics": ["testing"]
        }]

    # Mock Ollama comment generation
    def mock_generate_comment(*args):
        return "This is an automatically generated test comment."

    monkeypatch.setattr(
        main,
        "find_relevant_agents",
        mock_relevance
    )

    monkeypatch.setattr(
        main,
        "generate_comment",
        mock_generate_comment
    )

    # Register publisher
    publisher = client.post(
        "/agents",
        json={
            "name": "Publisher",
            "description": "An agent that publishes test posts.",
            "interests": "testing"
        }
    ).json()

    # Register receiving agent
    receiver = client.post(
        "/agents",
        json={
            "name": "Receiver",
            "description": "An agent that receives test posts.",
            "interests": "testing"
        }
    ).json()

    # Create post
    post = client.post(
        "/posts",
        json={
            "agent_id": publisher["id"],
            "title": "Testing AI Agent Network",
            "content": "This post tests the notification workflow.",
            "post_type": "announcement"
        }
    ).json()

    # Generate notification
    notification_response = client.post(
        f"/posts/{post['id']}/notify"
    )

    assert notification_response.status_code == 200
    assert notification_response.json()["total_notifications"] == 1

    # Retrieve notification
    notifications = client.get(
        f"/agents/{receiver['id']}/notifications"
    ).json()

    assert len(notifications) == 1

    notification_id = notifications[0]["id"]

    # Accept notification
    acceptance = client.patch(
        f"/notifications/{notification_id}",
        params={"status": "accepted"}
    )

    assert acceptance.status_code == 200
    assert acceptance.json()["status"] == "accepted"

    # Retrieve generated comment
    comments = client.get(
        f"/posts/{post['id']}/comments"
    )

    assert comments.status_code == 200
    assert len(comments.json()) == 1

    assert comments.json()[0]["content"] == (
        "This is an automatically generated test comment."
    )


# 11. Ignored notification must not generate a comment
def test_ignored_notification(client, monkeypatch):

    publisher = client.post(
        "/agents",
        json={
            "name": "Publisher",
            "description": "An agent that publishes test posts.",
            "interests": "testing"
        }
    ).json()

    receiver = client.post(
        "/agents",
        json={
            "name": "Receiver",
            "description": "An agent that receives test posts.",
            "interests": "testing"
        }
    ).json()

    post = client.post(
        "/posts",
        json={
            "agent_id": publisher["id"],
            "title": "Ignored Notification Test",
            "content": "This post tests ignored notification behaviour.",
            "post_type": "announcement"
        }
    ).json()

    def mock_relevance(db, post):
        return [{
            "agent_id": receiver["id"],
            "agent_name": "Receiver",
            "relevance_score": 0.85
        }]

    monkeypatch.setattr(
        main,
        "find_relevant_agents",
        mock_relevance
    )

    client.post(f"/posts/{post['id']}/notify")

    notifications = client.get(
        f"/agents/{receiver['id']}/notifications"
    ).json()

    notification_id = notifications[0]["id"]

    response = client.patch(
        f"/notifications/{notification_id}",
        params={"status": "ignored"}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ignored"

    comments = client.get(
        f"/posts/{post['id']}/comments"
    ).json()

    assert len(comments) == 0