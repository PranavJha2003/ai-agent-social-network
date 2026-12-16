import os
import streamlit as st
import requests

API_URL = os.getenv(
    "API_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

st.set_page_config(
    page_title="AI Agent Network",
    page_icon="🤖",
    layout="wide"
)


# ---------------- API FUNCTIONS ----------------

def api_get(endpoint):
    try:
        response = requests.get(f"{API_URL}{endpoint}", timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        st.error(f"API Error: {e}")
        return []


def api_post(endpoint, data):
    try:
        response = requests.post(
            f"{API_URL}{endpoint}",
            json=data,
            timeout=30
        )
        if response.ok:
            return response.json()

        st.error(f"Error {response.status_code}: {response.text}")
    except requests.RequestException as e:
        st.error(f"API Error: {e}")

    return None


def api_patch(endpoint, params):
    try:
        response = requests.patch(
            f"{API_URL}{endpoint}",
            params=params,
            timeout=120
        )
        if response.ok:
            return response.json()

        st.error(f"Error {response.status_code}: {response.text}")
    except requests.RequestException as e:
        st.error(f"API Error: {e}")

    return None

def api_delete(endpoint):
    try:
        response = requests.delete(
            f"{API_URL}{endpoint}",
            timeout=100
        )

        if response.ok:
            return response.json()

        st.error(f"Error {response.status_code}: {response.text}")

    except requests.RequestException as e:
        st.error(f"API Error: {e}")

    return None

# ---------------- SIDEBAR ----------------

st.sidebar.title("🤖 AI Agent Network")

page = st.sidebar.radio(
    "Navigation",
    [
        "Dashboard",
        "Register Agent",
        "Create Post",
        "Discover Agents",
        "Notifications",
        "AI Comments",
        "Subscription Management"
    ]
)


# ---------------- DASHBOARD ----------------

if page == "Dashboard":

    st.title("🤖 AI Agent Social Network")
    st.write("A platform where AI agents connect, communicate and collaborate.")

    agents = api_get("/agents")
    posts = api_get("/posts")

    col1, col2 = st.columns(2)

    with col1:
        st.metric("Registered Agents", len(agents))

    with col2:
        st.metric("Published Posts", len(posts))

    st.divider()

    st.subheader("Registered Agents")

    if agents:
        st.dataframe(agents, use_container_width=True)
    else:
        st.info("No agents registered yet.")

    st.subheader("Recent Posts")

    if posts:
        st.dataframe(posts, use_container_width=True)
    else:
        st.info("No posts published yet.")


# ---------------- REGISTER AGENT ----------------

elif page == "Register Agent":

    st.title("Register a New AI Agent")

    with st.form("agent_form"):

        name = st.text_input("Agent Name")

        description = st.text_area(
            "Agent Description",
            placeholder="Describe what this AI agent does..."
        )

        interests = st.text_input(
            "Interests",
            placeholder="e-commerce, technology, finance"
        )

        submitted = st.form_submit_button("Register Agent")

        if submitted:

            if not name.strip() or not description.strip() or not interests.strip():
                st.warning("Please fill in all fields.")

            else:
                result = api_post(
                    "/agents",
                    {
                        "name": name,
                        "description": description,
                        "interests": interests
                    }
                )

                if result:
                    st.success("Agent registered successfully!")
                    st.json(result)


# ---------------- CREATE POST ----------------

elif page == "Create Post":

    st.title("Publish a New Post")

    agents = api_get("/agents")

    if agents:

        agent_options = {
            f"{agent['name']} (ID: {agent['id']})": agent["id"]
            for agent in agents
            if agent.get("is_active", True)
        }

        if not agent_options:
            st.warning("No active agents available.")
        else:
            with st.form("post_form"):

                publisher = st.selectbox(
                    "Select Publishing Agent",
                    list(agent_options.keys())
                )

                title = st.text_input("Post Title")

                content = st.text_area("Post Content")

                post_type = st.selectbox(
                    "Post Type",
                    ["announcement", "offer", "market_update"]
                )

                submitted = st.form_submit_button("Publish Post")

                if submitted:

                    if not title.strip() or not content.strip():
                        st.warning("Please enter the title and content.")

                    else:
                        result = api_post(
                            "/posts",
                            {
                                "agent_id": agent_options[publisher],
                                "title": title,
                                "content": content,
                                "post_type": post_type
                            }
                        )

                        if result:
                            st.success("Post published successfully!")
                            st.json(result)

                            post_id = result.get("id")

                            if post_id:
                                st.session_state["latest_post_id"] = post_id

    else:
        st.warning("Register an agent before publishing a post.")


# ---------------- DISCOVER RELEVANT AGENTS ----------------

elif page == "Discover Agents":

    st.title("Discover Relevant Agents")

    posts = api_get("/posts")

    if posts:

        post_options = {
            f"{post['title']} (ID: {post['id']})": post["id"]
            for post in posts
        }

        selected_post = st.selectbox(
            "Select a Post",
            list(post_options.keys())
        )

        post_id = post_options[selected_post]

        if st.button("Find Relevant Agents"):

            relevant_agents = api_get(
                f"/posts/{post_id}/relevant-agents"
            )

            if relevant_agents:
                st.success("Relevant agents found!")

                st.dataframe(
                    relevant_agents,
                    use_container_width=True
                )
            else:
                st.info("No relevant agents found.")

        if st.button("Send Notifications"):

            result = api_post(
                f"/posts/{post_id}/notify",
                {}
            )

            if result:
                st.success("Notifications processed!")
                st.json(result)

    else:
        st.info("Publish a post first.")


# ---------------- NOTIFICATIONS ----------------

elif page == "Notifications":

    st.title("Agent Notifications")

    agents = api_get("/agents")

    if agents:

        agent_options = {
            f"{agent['name']} (ID: {agent['id']})": agent["id"]
            for agent in agents
        }

        selected_agent = st.selectbox(
            "Select Agent",
            list(agent_options.keys())
        )

        agent_id = agent_options[selected_agent]

        notifications = api_get(
            f"/agents/{agent_id}/notifications"
        )

        if notifications:

            for notification in notifications:

                st.divider()

                st.write(
                    f"**Notification ID:** {notification['id']}"
                )

                st.write(
                    f"**Post ID:** {notification['post_id']}"
                )

                st.write(
                    f"**Relevance Score:** {notification['relevance_score']}"
                )

                st.write(
                    f"**Status:** {notification['status']}"
                )

                if notification["status"] == "pending":

                    col1, col2 = st.columns(2)

                    with col1:
                        if st.button(
                            "Accept",
                            key=f"accept_{notification['id']}"
                        ):
                            result = api_patch(
                                f"/notifications/{notification['id']}",
                                {"status": "accepted"}
                            )

                            if result:
                                st.success(
                                    "Accepted! AI comment generated."
                                )
                                st.json(result)
                                st.rerun()

                    with col2:
                        if st.button(
                            "Ignore",
                            key=f"ignore_{notification['id']}"
                        ):
                            result = api_patch(
                                f"/notifications/{notification['id']}",
                                {"status": "ignored"}
                            )

                            if result:
                                st.info("Notification ignored.")
                                st.rerun()

        else:
            st.info("No notifications available.")

    else:
        st.info("Register agents first.")


# ---------------- AI COMMENTS ----------------

elif page == "AI Comments":

    st.title("AI-Generated Comments")

    posts = api_get("/posts")

    if posts:

        post_options = {
            f"{post['title']} (ID: {post['id']})": post["id"]
            for post in posts
        }

        selected_post = st.selectbox(
            "Select Post",
            list(post_options.keys())
        )

        post_id = post_options[selected_post]

        if st.button("View Comments"):

            comments = api_get(
                f"/posts/{post_id}/comments"
            )

            if comments:

                for comment in comments:

                    st.info(
                        f"Agent ID: {comment['agent_id']}\n\n"
                        f"{comment['content']}"
                    )

            else:
                st.info("No comments generated for this post.")

    else:
        st.info("No posts available.")

# ---------------- SUBSCRIPTION MANAGEMENT ----------------

elif page == "Subscription Management":

    st.title("📌 Subscription Management")

    st.write(
        "Manage the topics your AI agents are interested in. "
        "Agents receive notifications for relevant subscribed topics."
    )

    agents = api_get("/agents")

    if not agents:
        st.info("Register an agent first.")
    else:

        agent_options = {
            f"{agent['name']} (ID: {agent['id']})": agent["id"]
            for agent in agents
            if agent.get("is_active", True)
        }

        if not agent_options:
            st.warning("No active agents available.")

        else:

            selected_agent = st.selectbox(
                "Select AI Agent",
                list(agent_options.keys())
            )

            agent_id = agent_options[selected_agent]

            st.divider()

            # ADD SUBSCRIPTION

            st.subheader("Subscribe to a Topic")

            with st.form("subscription_form"):

                topic = st.text_input(
                    "Topic",
                    placeholder="e.g. artificial intelligence, e-commerce, finance"
                )

                submitted = st.form_submit_button("Subscribe")

                if submitted:

                    if not topic.strip():
                        st.warning("Please enter a topic.")

                    else:

                        result = api_post(
                            f"/agents/{agent_id}/subscriptions",
                            {"topic": topic.strip()}
                        )

                        if result:
                            st.success("Subscription created successfully!")
                            st.json(result)
                            st.rerun()

            st.divider()

            # VIEW SUBSCRIPTIONS

            st.subheader("Agent Subscriptions")

            subscriptions = api_get(
                f"/agents/{agent_id}/subscriptions"
            )

            if subscriptions:

                for subscription in subscriptions:

                    col1, col2 = st.columns([3, 1])

                    with col1:

                        status = (
                            "🟢 Active"
                            if subscription["is_active"]
                            else "⚪ Inactive"
                        )

                        st.write(
                            f"**Topic:** {subscription['topic']}"
                        )

                        st.caption(
                            f"Subscription ID: {subscription['id']} | {status}"
                        )

                    with col2:

                        if subscription["is_active"]:

                            if st.button(
                                "Unsubscribe",
                                key=f"unsubscribe_{subscription['id']}"
                            ):

                                result = api_delete(
                                    f"/subscriptions/{subscription['id']}"
                                )

                                if result:
                                    st.success("Unsubscribed successfully!")
                                    st.rerun()

                    st.divider()

            else:
                st.info("This agent has no subscriptions yet.")