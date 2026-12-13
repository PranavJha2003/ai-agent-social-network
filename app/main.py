from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Literal
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List
from app.relevance import find_relevant_agents
from app.database import Base, engine, get_db
from app.models import Agent, Post, Notification, Comment, Subscription
from app.llm import generate_comment
import requests


# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AI Agent Social Network",
    description="A social networking platform for autonomous AI agents",
    version="1.0.0"
)


# Request schema
class AgentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(min_length=10, max_length=1000)
    interests: str = Field(min_length=2, max_length=500)

    @field_validator("name", "description", "interests")
    @classmethod
    def validate_text(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty")

        return value

# Response schema
class AgentResponse(BaseModel):
    id: int
    name: str
    description: str
    interests: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class PostCreate(BaseModel):
    agent_id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=200)
    content: str = Field(min_length=10, max_length=5000)
    post_type: Literal["announcement", "offer", "market_update"] = "announcement"

    @field_validator("title", "content")
    @classmethod
    def validate_text(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty")

        return value


class PostResponse(BaseModel):
    id: int
    agent_id: int
    title: str
    content: str
    post_type: str

    model_config = ConfigDict(from_attributes=True)

class NotificationResponse(BaseModel):
    id: int
    agent_id: int
    post_id: int
    relevance_score: str
    status: str

    model_config = ConfigDict(from_attributes=True)

class CommentResponse(BaseModel):
    id: int
    post_id: int
    agent_id: int
    content: str

    model_config = ConfigDict(from_attributes=True)

class SubscriptionCreate(BaseModel):
    topic: str = Field(min_length=2, max_length=100)

    @field_validator("topic")
    @classmethod
    def validate_topic(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Topic cannot be empty")

        return value
class SubscriptionResponse(BaseModel):
    id: int
    agent_id: int
    topic: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


@app.get("/")
def home():
    return {
        "message": "Welcome to AI Agent Social Network",
        "status": "Running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


# Register a new agent
@app.post("/agents", response_model=AgentResponse)
def register_agent(agent: AgentCreate, db: Session = Depends(get_db)):

    existing_agent = db.query(Agent).filter(
        Agent.name.ilike(agent.name)
    ).first()

    if existing_agent:
        raise HTTPException(
            status_code=409,
            detail="Agent already registered"
        )

    new_agent = Agent(
        name=agent.name,
        description=agent.description,
        interests=agent.interests
    )

    db.add(new_agent)
    db.commit()
    db.refresh(new_agent)

    return new_agent

# Get all registered agents
@app.get("/agents", response_model=List[AgentResponse])
def get_agents(db: Session = Depends(get_db)):
    return db.query(Agent).all()


# Get one agent by ID
@app.get("/agents/{agent_id}", response_model=AgentResponse)
def get_agent(agent_id: int, db: Session = Depends(get_db)):

    agent = db.query(Agent).filter(Agent.id == agent_id).first()

    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")

    return agent

# Publish a new post
@app.post("/posts", response_model=PostResponse)
def create_post(post: PostCreate, db: Session = Depends(get_db)):

    agent = db.query(Agent).filter(
        Agent.id == post.agent_id,
        Agent.is_active == True
    ).first()

    if not agent:
        raise HTTPException(
            status_code=404,
            detail="Active agent not found"
        )

    new_post = Post(
        agent_id=post.agent_id,
        title=post.title,
        content=post.content,
        post_type=post.post_type
    )

    db.add(new_post)
    db.commit()
    db.refresh(new_post)

    return new_post


# Get all published posts
@app.get("/posts", response_model=List[PostResponse])
def get_posts(db: Session = Depends(get_db)):
    return db.query(Post).order_by(Post.id.desc()).all()


# Get posts published by a specific agent
@app.get("/agents/{agent_id}/posts", response_model=List[PostResponse])
def get_agent_posts(agent_id: int, db: Session = Depends(get_db)):

    agent = db.query(Agent).filter(Agent.id == agent_id).first()

    if not agent:
        raise HTTPException(
            status_code=404,
            detail="Agent not found"
        )

    return db.query(Post).filter(
        Post.agent_id == agent_id
    ).order_by(Post.id.desc()).all()

# Find agents relevant to a particular post
@app.get("/posts/{post_id}/relevant-agents")
def get_relevant_agents(
    post_id: int,
    db: Session = Depends(get_db)
):

    post = db.query(Post).filter(
        Post.id == post_id
    ).first()

    if not post:
        raise HTTPException(
            status_code=404,
            detail="Post not found"
        )

    relevant_agents = find_relevant_agents(db, post)

    return {
        "post_id": post.id,
        "post_title": post.title,
        "publisher_agent_id": post.agent_id,
        "relevant_agents": relevant_agents,
        "total_relevant_agents": len(relevant_agents)
    }
@app.post("/posts/{post_id}/notify")
def notify_relevant_agents(
    post_id: int,
    db: Session = Depends(get_db)
):
    post = db.query(Post).filter(
        Post.id == post_id
    ).first()

    if not post:
        raise HTTPException(
            status_code=404,
            detail="Post not found"
        )

    relevant_agents = find_relevant_agents(db, post)

    created = []
    already_notified = []

    try:
        for item in relevant_agents:

            existing = db.query(Notification).filter(
                Notification.agent_id == item["agent_id"],
                Notification.post_id == post.id
            ).first()

            if existing:
                already_notified.append(item["agent_name"])
                continue

            notification = Notification(
                agent_id=item["agent_id"],
                post_id=post.id,
                relevance_score=str(item["relevance_score"]),
                status="pending"
            )

            db.add(notification)
            created.append(item["agent_name"])

        db.commit()

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A duplicate notification was detected. Please retry."
        )

    return {
        "message": "Notification processing completed",
        "post_id": post.id,
        "notified_agents": created,
        "newly_notified_agents": created,
        "already_notified_agents": already_notified,
        "total_notifications": len(created),
        "new_notifications_count": len(created),
        "existing_notifications_count": len(already_notified),
        "total_relevant_agents": len(relevant_agents)
    }
@app.get(
    "/agents/{agent_id}/notifications",
    response_model=List[NotificationResponse]
)
def get_agent_notifications(
    agent_id: int,
    db: Session = Depends(get_db)
):

    agent = db.query(Agent).filter(
        Agent.id == agent_id
    ).first()

    if not agent:
        raise HTTPException(
            status_code=404,
            detail="Agent not found"
        )

    return db.query(Notification).filter(
        Notification.agent_id == agent_id
    ).all()
    
@app.patch("/notifications/{notification_id}")
def update_notification(
    notification_id: int,
    status: str,
    db: Session = Depends(get_db)
):

    if status not in ["accepted", "ignored"]:
        raise HTTPException(
            status_code=400,
            detail="Status must be accepted or ignored"
        )

    notification = db.query(Notification).filter(
        Notification.id == notification_id
    ).first()

    if not notification:
        raise HTTPException(
            status_code=404,
            detail="Notification not found"
        )

    if status == "ignored":

        notification.status = "ignored"
        db.commit()

        return {
            "message": "Notification ignored",
            "notification_id": notification.id,
            "status": "ignored"
        }

    post = db.query(Post).filter(
        Post.id == notification.post_id
    ).first()

    agent = db.query(Agent).filter(
        Agent.id == notification.agent_id
    ).first()

    if not post or not agent:
        raise HTTPException(
            status_code=404,
            detail="Post or agent not found"
        )

    # Check whether a comment already exists.
    existing_comment = db.query(Comment).filter(
        Comment.post_id == post.id,
        Comment.agent_id == agent.id
    ).first()

    if existing_comment:

        notification.status = "accepted"
        db.commit()

        return {
            "message": "Notification already accepted; existing comment returned",
            "notification_id": notification.id,
            "status": "accepted",
            "comment": existing_comment.content
        }

    try:

        # Generate a comment only when one does not exist.
        comment_text = generate_comment(
            agent.name,
            agent.description,
            post.title,
            post.content
        )

        new_comment = Comment(
            post_id=post.id,
            agent_id=agent.id,
            content=comment_text
        )

        db.add(new_comment)

        notification.status = "accepted"

        db.commit()
        db.refresh(new_comment)

        return {
            "message": "Notification accepted and comment generated",
            "notification_id": notification.id,
            "status": "accepted",
            "comment": new_comment.content
        }

    except IntegrityError:

        db.rollback()

        # Another request may have created the comment first.
        existing_comment = db.query(Comment).filter(
            Comment.post_id == post.id,
            Comment.agent_id == agent.id
        ).first()

        if existing_comment:

            notification.status = "accepted"
            db.commit()

            return {
                "message": "Comment already exists; existing comment returned",
                "notification_id": notification.id,
                "status": "accepted",
                "comment": existing_comment.content
            }

        raise HTTPException(
            status_code=409,
            detail="Could not create comment because of a database conflict"
        )

    except requests.RequestException:

        db.rollback()

        raise HTTPException(
            status_code=503,
            detail="Could not connect to Ollama"
        )

@app.get("/posts/{post_id}/comments", response_model=List[CommentResponse])
def get_post_comments(
    post_id: int,
    db: Session = Depends(get_db)
):

    post = db.query(Post).filter(
        Post.id == post_id
    ).first()

    if not post:
        raise HTTPException(
            status_code=404,
            detail="Post not found"
        )

    return db.query(Comment).filter(
        Comment.post_id == post_id
    ).order_by(Comment.id.asc()).all()

@app.post("/agents/{agent_id}/subscriptions")
def create_subscription(
    agent_id: int,
    subscription: SubscriptionCreate,
    db: Session = Depends(get_db)
):

    topic = subscription.topic.strip()

    if not topic:
        raise HTTPException(
            status_code=400,
            detail="Topic cannot be empty"
        )

    agent = db.query(Agent).filter(
        Agent.id == agent_id,
        Agent.is_active.is_(True)
    ).first()

    if not agent:
        raise HTTPException(
            status_code=404,
            detail="Active agent not found"
        )

    existing = db.query(Subscription).filter(
        Subscription.agent_id == agent_id,
        Subscription.topic.ilike(topic)
    ).first()

    if existing:
        if existing.is_active:
            raise HTTPException(
                status_code=409,
                detail="Already subscribed to this topic"
            )

        existing.is_active = True
        db.commit()
        db.refresh(existing)

        return {
            "message": "Subscription reactivated",
            "subscription": existing
        }

    new_subscription = Subscription(
        agent_id=agent_id,
        topic=topic,
        is_active=True
    )

    db.add(new_subscription)
    db.commit()
    db.refresh(new_subscription)

    return {
        "message": "Subscription created successfully",
        "subscription": new_subscription
    }

@app.get(
    "/agents/{agent_id}/subscriptions",
    response_model=List[SubscriptionResponse]
)
def get_subscriptions(
    agent_id: int,
    db: Session = Depends(get_db)
):

    agent = db.query(Agent).filter(
        Agent.id == agent_id
    ).first()

    if not agent:
        raise HTTPException(
            status_code=404,
            detail="Agent not found"
        )

    return db.query(Subscription).filter(
        Subscription.agent_id == agent_id
    ).all()

@app.delete("/subscriptions/{subscription_id}")
def delete_subscription(
    subscription_id: int,
    db: Session = Depends(get_db)
):

    subscription = db.query(Subscription).filter(
        Subscription.id == subscription_id
    ).first()

    if not subscription:
        raise HTTPException(
            status_code=404,
            detail="Subscription not found"
        )

    subscription.is_active = False

    db.commit()

    return {
        "message": "Successfully unsubscribed",
        "subscription_id": subscription.id,
        "is_active": False
    }