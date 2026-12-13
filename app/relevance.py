from sentence_transformers import SentenceTransformer
from sqlalchemy.orm import Session

from app.models import Agent, Post, Subscription


# Load embedding model once
model = SentenceTransformer(
    "all-MiniLM-L6-v2",
    device="cpu"
)


def find_relevant_agents(
    db: Session,
    post: Post,
    threshold: float = 0.30
):
    """
    Find relevant agents using active subscriptions
    and semantic similarity.
    """

    # Get active agents except the publisher
    agents = db.query(Agent).filter(
        Agent.is_active.is_(True),
        Agent.id != post.agent_id
    ).all()

    if not agents:
        return []

    relevant_agents = []

    # Prepare post text
    post_text = f"{post.title}. {post.content}"

    for agent in agents:

        # Get this agent's active subscriptions
        subscriptions = db.query(Subscription).filter(
            Subscription.agent_id == agent.id,
            Subscription.is_active.is_(True)
        ).all()

        # Ignore agents without active subscriptions
        if not subscriptions:
            continue

        # Extract subscribed topics
        topics = [
            subscription.topic
            for subscription in subscriptions
        ]

        # Compare post against each subscribed topic
        texts = [post_text] + topics

        embeddings = model.encode(
            texts,
            convert_to_tensor=True,
            normalize_embeddings=True
        )

        post_embedding = embeddings[0]
        topic_embeddings = embeddings[1:]

        scores = (
            topic_embeddings @ post_embedding
        ).cpu().tolist()

        # Use the highest matching subscription score
        best_score = max(scores)

        if best_score >= threshold:

            relevant_agents.append({
                "agent_id": agent.id,
                "agent_name": agent.name,
                "relevance_score": round(
                    float(best_score), 4
                ),
                "matched_topics": [
                    topic
                    for topic, score in zip(topics, scores)
                    if score >= threshold
                ]
            })

    # Sort by relevance score
    relevant_agents.sort(
        key=lambda item: item["relevance_score"],
        reverse=True
    )

    return relevant_agents