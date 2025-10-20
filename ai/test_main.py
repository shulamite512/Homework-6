from fastapi.testclient import TestClient
from main import app
import os
import pytest
from datetime import datetime

client = TestClient(app)

def test_chat_endpoint():
    # Test data
    request_data = {
        "user_id": "test_user",
        "session_id": "test_session",
        "message": "Hello, how are you?"
    }
    
    # Make sure OPENAI_API_KEY is set
    if not os.getenv("OPENAI_API_KEY"):
        pytest.skip("OPENAI_API_KEY not set")
    
    # Test the chat endpoint
    response = client.post("/api/chat", json=request_data)
    assert response.status_code == 200
    data = response.json()
    
    # Check response structure
    assert "reply" in data
    assert "short_term_messages_used" in data
    assert "summary_used" in data
    assert isinstance(data["reply"], str)
    assert isinstance(data["short_term_messages_used"], int)

def test_memory_endpoint():
    # Test user ID
    user_id = "test_user"
    
    # Test the memory endpoint
    response = client.get(f"/api/memory/{user_id}")
    assert response.status_code == 200
    data = response.json()
    
    # Check response structure
    assert "messages" in data
    assert "summaries" in data
    assert isinstance(data["messages"], list)
    assert isinstance(data["summaries"], list)

def test_aggregate_endpoint():
    # Test user ID
    user_id = "test_user"
    
    # Test the aggregate endpoint
    response = client.get(f"/api/aggregate/{user_id}")
    assert response.status_code == 200
    data = response.json()
    
    # Check response structure
    assert "daily_message_counts" in data
    assert isinstance(data["daily_message_counts"], list)
    
    # Check data format in daily_message_counts
    if data["daily_message_counts"]:
        sample_count = data["daily_message_counts"][0]
        assert "_id" in sample_count  # Date string
        assert "count" in sample_count  # Message count