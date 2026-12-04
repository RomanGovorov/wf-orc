# Advanced Examples: API Design Principles

> Extended working examples for [`SKILL.md`](SKILL.md) — companion to [`examples.md`](examples.md).

## Example 4: Complete Idempotency Implementation

```python
# app/core/idempotency.py
import hashlib
import json
import redis.asyncio as redis
from fastapi import Header, HTTPException

redis_client = redis.from_url("redis://localhost:6379")
IDEMPOTENCY_TTL = 24 * 60 * 60  # 24 hours

def _scope_key(user_id: str, key: str) -> str:
    """Scope keys per user to prevent cross-tenant collision."""
    return f"idempotency:{user_id}:{key}"

def _payload_hash(payload: dict) -> str:
    """Deterministic hash of request payload."""
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:32]

async def check_idempotency(
    user_id: str,
    idempotency_key: str,
    payload: dict,
) -> dict | None:
    """Check idempotency and return cached response if complete."""
    scoped = _scope_key(user_id, idempotency_key)
    payload_hash = _payload_hash(payload)
    
    # Try to claim atomically
    acquired = await redis_client.set(
        scoped, f"{payload_hash}|pending", nx=True, ex=IDEMPOTENCY_TTL
    )
    
    if not acquired:
        existing = await redis_client.get(scoped)
        existing_hash, status = existing.decode().split("|", 1)
        
        if existing_hash != payload_hash:
            raise HTTPException(
                409,
                detail={"error": "IdempotencyKeyReuseWithDifferentPayload"}
            )
        
        if status == "pending":
            raise HTTPException(409, detail={"error": "IdempotencyKeyInProgress"})
        
        # Complete — return cached response
        if status.startswith("complete:"):
            return json.loads(status.split(":", 1)[1])
    
    return None  # Not cached, proceed with operation

async def complete_idempotency(
    user_id: str,
    idempotency_key: str,
    payload: dict,
    result: dict,
):
    """Mark idempotency key as complete with response."""
    scoped = _scope_key(user_id, idempotency_key)
    payload_hash = _payload_hash(payload)
    
    await redis_client.set(
        scoped,
        f"{payload_hash}|complete:{json.dumps(result)}",
        ex=IDEMPOTENCY_TTL,
    )

async def fail_idempotency(user_id: str, idempotency_key: str):
    """Release idempotency key on failure."""
    scoped = _scope_key(user_id, idempotency_key)
    await redis_client.delete(scoped)

# Usage in endpoint
@router.post("/payments")
async def create_payment(
    request: Request,
    data: PaymentCreate,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
):
    user_id = request.state.user_id
    
    # Check idempotency
    cached = await check_idempotency(user_id, idempotency_key, data.model_dump())
    if cached:
        return cached
    
    try:
        result = await process_payment(data)
        await complete_idempotency(user_id, idempotency_key, data.model_dump(), result)
        return result
    except Exception:
        await fail_idempotency(user_id, idempotency_key)
        raise
```

## Example 5: Complete GraphQL Schema

### Schema Definition

```graphql
# schema.graphql
type Query {
  user(id: ID!): User
  users(
    first: Int = 20
    after: String
    search: String
    status: UserStatus
  ): UserConnection!
  
  order(id: ID!): Order
  orders(first: Int = 20, after: String): OrderConnection!
}

type Mutation {
  createUser(input: CreateUserInput!): CreateUserPayload!
  updateUser(id: ID!, input: UpdateUserInput!): UpdateUserPayload!
  deleteUser(id: ID!): DeleteUserPayload!
  
  createOrder(input: CreateOrderInput!): CreateOrderPayload!
}

type User {
  id: ID!
  email: String!
  name: String!
  status: UserStatus!
  createdAt: DateTime!
  
  # Relationships
  orders(first: Int = 20, after: String): OrderConnection!
  profile: UserProfile
}

enum UserStatus {
  ACTIVE
  INACTIVE
  SUSPENDED
}

type UserProfile {
  bio: String
  avatarUrl: String
}

type Order {
  id: ID!
  userId: ID!
  total: Decimal!
  status: OrderStatus!
  createdAt: DateTime!
  
  items: [OrderItem!]!
}

type OrderItem {
  productId: ID!
  quantity: Int!
  price: Decimal!
}

enum OrderStatus {
  PENDING
  CONFIRMED
  SHIPPED
  DELIVERED
  CANCELLED
}

# Relay-style pagination
type UserConnection {
  edges: [UserEdge!]!
  pageInfo: PageInfo!
  totalCount: Int!
}

type UserEdge {
  node: User!
  cursor: String!
}

type PageInfo {
  hasNextPage: Boolean!
  hasPreviousPage: Boolean!
  startCursor: String
  endCursor: String
}

# Input types
input CreateUserInput {
  email: String!
  name: String!
  password: String!
}

input UpdateUserInput {
  name: String
  status: UserStatus
}

input CreateOrderInput {
  items: [OrderItemInput!]!
}

input OrderItemInput {
  productId: ID!
  quantity: Int!
}

# Payload types
type CreateUserPayload {
  user: User
  errors: [Error!]
}

type UpdateUserPayload {
  user: User
  errors: [Error!]
}

type DeleteUserPayload {
  success: Boolean!
  errors: [Error!]
}

type CreateOrderPayload {
  order: Order
  errors: [Error!]
}

type Error {
  field: String
  message: String!
}

scalar DateTime
scalar Decimal
```

## Example 6: API Testing

### Pytest with httpx

```python
# tests/test_api.py
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app

@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c

@pytest_asyncio.fixture(autouse=True)
async def clean_db():
    """Truncate tables before each test."""
    await truncate_all_tables()
    yield

@pytest.mark.asyncio
async def test_create_user(client):
    resp = await client.post(
        "/api/v1/users",
        json={"email": "test@example.com", "name": "Test User"}
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "test@example.com"
    assert "id" in data

@pytest.mark.asyncio
async def test_create_user_duplicate(client):
    # Create first user
    await client.post(
        "/api/v1/users",
        json={"email": "test@example.com", "name": "Test"}
    )
    
    # Try to create duplicate
    resp = await client.post(
        "/api/v1/users",
        json={"email": "test@example.com", "name": "Test 2"}
    )
    assert resp.status_code == 409
    assert resp.json()["error"] == "Conflict"

@pytest.mark.asyncio
async def test_pagination(client):
    # Create 25 users
    for i in range(25):
        await client.post(
            "/api/v1/users",
            json={"email": f"user{i}@test.com", "name": f"User {i}"}
        )
    
    # First page
    resp = await client.get("/api/v1/users?page=1&page_size=10")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) == 10
    assert data["total"] == 25
    assert data["pages"] == 3
    
    # Second page
    resp = await client.get("/api/v1/users?page=2&page_size=10")
    data = resp.json()
    assert len(data["items"]) == 10

@pytest.mark.asyncio
async def test_get_nonexistent_user(client):
    resp = await client.get("/api/v1/users/99999")
    assert resp.status_code == 404
    assert resp.json()["error"] == "NotFound"
```

## Additional Resources

- **Core patterns:** See [`SKILL.md`](SKILL.md) for essential patterns
- **Basic examples:** See [`examples.md`](examples.md) for the core working examples
- **Advanced techniques:** See [`advanced.md`](advanced.md) for deep dives and edge cases
